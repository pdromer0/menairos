# Informe del hito 2

<!-- Lo genera `menairos informe 2`. Marca tus veredictos aquí mismo (6.2); `menairos cierre --aprobar` los lee. -->

Cambia `Versión: pendiente` por la versión que se publica (`X.Y.Z`): la etiqueta y la Release serán `vX.Y.Z`.

Versión: 3.2.0

## Decisiones marcadas

209 decisiones en el hito (89 de Pedro, 120 del agente); 70 marcadas, difíciles de revertir o de impacto alto o señaladas por el revisor (8).

Cambia cada `Veredicto: pendiente` por `aceptada`, `corregir` o `elevar-a-adr`.

### T-01-D1

- Tarea: T-01 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El color del run lo decide el publicador. Con implementar, corregir y cerrar, que la sesión falle no pone su job en rojo, metricas.json guarda cómo acabó y menairos publicar sale con 1 si no hay un PR abierto o actualizado. Revisar sigue como estaba y los workflows finos no cambian
>
> **Motivo:** Es el único que sabe si la tarea quedó entregada; la acción de Claude da por fallida una sesión buena si sus turnos pasan del tope
>
> **Alternativas:**
> - Subir el tope hasta que no salte
> - Un paso nuevo en los workflows finos que mire el PR

Veredicto: aceptada

### T-01-D2

- Tarea: T-01 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Falla cerrado: si la sesión falló y no hay metricas.json, o falta el plugin o la skill, el job de la sesión queda en rojo
>
> **Motivo:** Con continue-on-error, un fallo del que nadie dejara constancia acabaría en verde
>
> **Alternativas:**
> - Fiarse de que el publicador lo note por salida.json

Veredicto: aceptada

### T-01-D5

- Tarea: T-01 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** De cada denegación se guarda la orden filtrada y recortada a 200 caracteres, 50 como mucho, solo en metricas.json. El artefacto sigue caducando a los 7 días (P2)
>
> **Motivo:** En un repo público lo descarga cualquiera con sesión en GitHub, y un filtro por patrones no es perfecto
>
> **Alternativas:**
> - Guardarla también en el comentario
> - Alargar la vida del artefacto

Veredicto: aceptada

### T-01-D6

- Tarea: T-01 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El comentario de métricas y el informe del cierre cuentan las órdenes denegadas por programa, con la primera palabra de cada una y sin argumentos. Cuenta como otro si lleva un signo igual, si no es un nombre simple o si parece una clave (P2)
>
> **Motivo:** El comentario es permanente y no puede llevar secretos, y así el dato llega al cierre aunque caduque el artefacto
>
> **Alternativas:**
> - Saltar las asignaciones del principio: podría publicar un trozo de su valor
> - Dejar el dato solo en el artefacto

Veredicto: aceptada

### T-01-D9

- Tarea: T-01 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** sesion.dominios_documentacion se suma a los dominios de las plantillas. Su patrón es más estricto: el último tramo lleva letras o empieza por xn--, y no puede ser localhost
>
> **Motivo:** El patrón de las plantillas admite 127.0.0.1 y app.localhost, y cada dominio abre también la red de Bash
>
> **Alternativas:**
> - Usar el mismo patrón
> - Cambiar también el de las plantillas

Veredicto: aceptada

### T-01-D14

- Tarea: T-01 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El continue-on-error del paso de la sesión va fijo a true, y un test prohíbe expresiones en esa clave. Que una revisión o una sesión sin papel que falla deje el job en rojo lo hace el último paso
>
> **Motivo:** El runner la evalúa al acabar el paso, con los inputs ya cambiados por la acción (visto con el 2.338.2): inputs.papel salía vacío, y R3 y R4 quedaron en rojo con la tarea entregada
>
> **Alternativas:**
> - Leer el papel de una variable de entorno del job
> - Dos pasos de sesión, uno por clase de papel

Veredicto: aceptada

### T-03-D1

- Tarea: T-03 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Docker no entra en el H2: T-20 se cierra como no planificada y los datos van en SQLite (P1)
>
> **Motivo:** Con la evidencia delante: a la base de datos no se llega por localhost; solo por el proxy del sandbox, abriendo el puerto y metiendo un reenviador en la orden
>
> **Alternativas:**
> - Darlo por bueno con el reenviador y abrir la red del sandbox hacia el runner (T-20 lo construye)

Veredicto: aceptada

### T-03-D2

- Tarea: T-03 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La pregunta del navegador cuenta como «sí» con los navegadores de Playwright instalados por un paso sin modelo (P4)
>
> **Motivo:** El Chrome y el Chromium del runner no arrancan en el sandbox; los de Playwright sí, sin tocar ningún ajuste
>
> **Alternativas:**
> - Darlo por fallido y parar antes de T-12 hasta elegir entre alternativas

Veredicto: aceptada

### T-03-D4

- Tarea: T-03 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El único ajuste que se puede probar es la lista de red (dominios o 127.0.0.1:PUERTO); nunca excludedCommands, allowAllUnixSockets ni un sandbox más débil
>
> **Motivo:** Un «sí» que dependa de sacar órdenes del sandbox no vale para la sesión automática
>
> **Alternativas:**
> - Probar también ajustes que relajen el sandbox y anotar su coste

Veredicto: aceptada

### T-03-D5

- Tarea: T-03 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Si la sesión de hoy puede crear un socket Unix o hablar con Docker, se para y se avisa a Pedro antes de seguir
>
> **Motivo:** Sería un fallo de seguridad de todas las sesiones automáticas, no solo de la web
>
> **Alternativas:**
> - Terminar las pruebas y contarlo en el anexo

Veredicto: aceptada

### T-05-D1

- Tarea: T-05 · Decidida por: agente · Reversibilidad: reversible · Impacto: alto · Marcada por el revisor

> **Decisión:** El formato 2 se escribe con una cabecera «> **Formato:** 2. **Validaciones:** N. **En curso:** sí|no. **Actualizado:** fecha.» y, por hallazgo, un campo «**Etiqueta:** valor» por línea; en De Pedro caben además los avisos «- V2-R-05 dependía de V2-R-03, revocado» de lo que decidió Pedro; diseno.md recoge la sintaxis
>
> **Motivo:** diseno.md fija los campos y la tabla de estados pero no cómo se escriben; sin una sintaxis cerrada la CLI no puede leer ni escribir el informe, y T-06, T-07 y T-08 la necesitan. Sigue el estilo del formato anterior (elementos de lista con «**Campo:**»)
>
> **Alternativas:**
> - Un bloque YAML por hallazgo (más fácil de leer por máquina, pero Pedro lo lee y lo responde en el informe)
> - Una tabla markdown por hallazgo (E17 miraría sus celdas como si fuera de estados)

Veredicto: aceptada

### T-06-D1

- Tarea: T-06 · Decidida por: agente · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Sustituida por T-06-D11 (la respuesta de Pedro). Las herramientas del subagente eran Read, Grep, Glob, Edit y Bash: sin WebFetch, WebSearch, Write ni MCP. Bash quedaba solo para la capa 1 (menairos spec validar) y las instrucciones prohibían git, GitHub, la red y las redirecciones a ficheros
>
> **Motivo:** hito-2.md pide que el solucionador pase la capa 1 tras cada arreglo, y eso necesita Bash. El criterio separa «sus herramientas no incluyen la red» de «sus instrucciones prohíben git y GitHub», que solo tiene sentido si hay un Bash. Bash puede llegar a la red: lo frenan las instrucciones, los permisos de la sesión local y, después, la comprobación del diff
>
> **Alternativas:**
> - Sin Bash, y la capa 1 la pasa la sesión al recibir la respuesta (un arreglo con la capa 1 en rojo pararía el bucle, sin que el solucionador pueda corregirlo)
> - Bash(menairos spec validar *) en tools: no se pudo comprobar que Claude Code admita patrones en el tools de un subagente

Veredicto: aceptada

### T-06-D4

- Tarea: T-06 · Decidida por: agente · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Ningún hallazgo sin-resolver lo decide el solucionador, sea B3 o no: su veredicto tiene que ser de-pedro, con la clase que tenga, y a ese no se le aplican las reglas de clase y estado
>
> **Motivo:** En la tabla de estados de diseno.md, «El solucionador decide» no ocurre en sin-resolver; el criterio solo nombra el B3, pero aplicarlo a todos es lo más conservador. Lo propuso la revisión del plan
>
> **Alternativas:**
> - Solo el B3 sin-resolver (dejaría al solucionador cerrar uno que la tabla no le deja)
> - Rechazar un sin-resolver en la entrada (pararía el bucle en vez de mandárselo a Pedro)

Veredicto: aceptada

### T-06-D5

- Tarea: T-06 · Decidida por: agente · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Una tabla de estados que falta es refuerza (refuerza la regla 4, que es de Pedro), no mejora, así que no cuenta en el tope de cinco mejoras aceptadas. El tope cuenta las mejora con resuelto
>
> **Motivo:** V2-R-11 a V2-R-14: las tablas que faltaban no cuentan en el tope porque las pide la regla 4. Con la clase, la CLI cuenta el tope sin saber qué es una tabla
>
> **Alternativas:**
> - Un campo aparte en la respuesta para marcar las tablas (más formato para lo mismo)
> - Contar todas las mejoras resueltas (rechazaría una respuesta correcta)

Veredicto: aceptada

### T-06-D11

- Tarea: T-06 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** A: el subagente va sin Bash (tools: Read, Grep, Glob, Edit). La capa 1 la pasa el bucle (T-07) al recibir su respuesta, sin contar lo pendiente del informe en curso; hito-2.md#solucionador y la tabla de piezas de diseno.md lo dicen, y el encargo ya no le da ninguna orden
>
> **Motivo:** Respuesta de Pedro al escalado
>
> **Alternativas:**
> - B: Bash restringido a la capa 1 con un patrón en tools (Bash(menairos spec validar:*)); si Claude Code no lo admite, sin Bash
> - C: dejarlo como estaba, con Bash entero, y la red, git y GitHub frenados solo por las instrucciones, los permisos de la sesión y la comprobación del diff

Veredicto: aceptada

### T-07-D1

- Tarea: T-07 · Decidida por: agente · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El solucionador va en dos pasos por vuelta: primero clasifica sin tocar ningún documento (modo clasificar); la CLI aparca, cuenta los bloqueantes y elige la celda de la tabla; solo si la celda arregla, un segundo paso aplica lo que toca (modo aplicar). El modo va en la tercera línea del encargo
>
> **Motivo:** Es la única forma de cumplir a la vez la tabla y sus reglas: lo aparcado no se arregla, «no bajan» para sin arreglar, la propuesta de no-converge va al informe sin aplicarse cuando además no bajan, y la revisión corta y la Pasada no arreglan. Con un solo paso, el solucionador ya habría tocado los documentos antes de que la CLI sepa qué celda vale
>
> **Alternativas:**
> - Un solo paso, y deshacer después lo que no tocaba (se pierde trabajo y el diff de la vuelta mezcla lo aplicado y lo deshecho)
> - Un solo paso, y que el solucionador decida la celda (la tabla dejaría de ser de la CLI y no se podría probar sin modelo)

Veredicto: aceptada

### T-07-D8

- Tarea: T-07 · Decidida por: agente · Reversibilidad: reversible · Impacto: bajo · Marcada por el revisor

> **Decisión:** El revisor marca una tarea grande con un hallazgo sobre docs/specs/hito-N.tareas.yaml § T-xx cuyo texto empieza por «(grande)», tras su caso si es bloqueante. La primera vez va marcada y el solucionador no la parte; la segunda vuelta seguida va con partir y su clase es refuerza o, si cambia qué tareas son críticas, alcance-coste-autonomia
>
> **Motivo:** La regla 5 dice «si el revisor la marca dos vueltas seguidas, se parte», y la CLI tiene que poder contarlo sin modelo
>
> **Alternativas:**
> - Una sección nueva en el informe (cambia el formato que leen T-05 y Codex)

Veredicto: aceptada

### T-07-D11

- Tarea: T-07 · Decidida por: agente · Reversibilidad: reversible · Impacto: alto · Marcada por el revisor

> **Decisión:** La skill deja sin pedir permiso las órdenes de menairos spec bucle, también codex, que envía los documentos a OpenAI
>
> **Motivo:** El criterio pide que /validar-spec lleve el bucle sin preguntar a Pedro hasta el informe; Codex es el revisor que Pedro elige en menairos.toml (revisores.spec). Antes, la revisión con Codex pedía permiso cada vez
>
> **Alternativas:**
> - Seguir pidiendo permiso para codex (hasta cinco preguntas por validación, en contra del criterio)

Veredicto: aceptada

### T-08-D6

- Tarea: T-08 · Decidida por: agente · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La pasada decide primero lo desbloqueado o reabierto (la CLI le pasa al solucionador las decisiones de Pedro con su campo decision_de_pedro), aplica, y revisa solo el diff desde el commit de las respuestas. Con un bloqueante nuevo vuelve al informe sin arreglarlo
>
> **Motivo:** El criterio pide que revise solo lo que cambió. Partir el diff del commit de las respuestas deja fuera lo que Pedro ya decidió
>
> **Alternativas:**
> - Una revisión completa tras las respuestas (gasta cuota y vuelve a encontrar lo ya resuelto)

Veredicto: aceptada

### T-10-D6

- Tarea: T-10 · Decidida por: agente · Reversibilidad: reversible · Impacto: bajo · Marcada por el revisor

> **Decisión:** Una fase «tocada» es una de la 1 a la 6 cuyos encabezados (spec_phases.SECTIONS) son la sección de destino de un propuesto o una que la contiene (en un añadido, también su «Dentro de» y su propio encabezado). En un hito con diff, reabrir solo marca «a revisar» esas dependientes, y al cerrar la reabierta se vuelve a mirar; la 7 y la 8 se marcan como siempre
>
> **Motivo:** El diff se escribe después de reabrir, así que mirar solo al reabrir dejaría sin reconfirmar una fase que el diff toca más tarde. La 7 y la 8 escriben hitos.md y hito-N.md, que el diff no cubre: no se puede saber si las toca, y lo conservador es reconfirmarlas
>
> **Alternativas:**
> - Mirar solo al reabrir (una fase tocada después no se reconfirmaría)
> - Tratar la 7 y la 8 como no tocadas (dejaría sin revisar las tareas tras un cambio de diseño)
> - Marcar cualquier fase tocada, dependa o no de la reabierta (cambia qué significa reabrir y la especificación no lo pide)

Veredicto: aceptada

### T-11-D5

- Tarea: T-11 · Decidida por: agente · Reversibilidad: reversible · Impacto: bajo · Marcada por el revisor

> **Decisión:** Pedro corrige su tiempo cambiando su línea del Resumen por «N min (corregido por Pedro; medido: M min)». La CLI la conserva, pone al día lo medido y lo deja dicho en la línea; una línea de tiempo que no es la que escribe la CLI ni esa forma, la deja tal cual. Le llegaron a Pedro: los de una clase suya, los que están en De Pedro y lo que decidió él sin haber revocado algo del solucionador
>
> **Motivo:** El criterio dice «en el informe»: editar su línea es lo más simple y no necesita otra orden que se desfase. Si la CLI pisara lo que Pedro escribe de otra manera, se perdería su corrección sin avisar: lo que no entiende es suyo. Una decisión que Pedro tomó solo porque revocó algo no es una pregunta que le llegara
>
> **Alternativas:**
> - Una orden spec tiempo corregir (otra forma de hacer lo mismo y otro permiso)
> - Aceptar cualquier texto como corrección (no se sabría qué número leer)

Veredicto: aceptada

### T-12-D1

- Tarea: T-12 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El instalador de los navegadores, que es código de Playwright, corre encerrado en bubblewrap: ve los programas del sistema y el proyecto en solo lectura, escribe solo en un /tmp vacío y en su carpeta, con red, sin sudo, sin los sockets del disco y sin variables. Nunca con --with-deps (P1)
>
> **Motivo:** La instalación no puede ejecutar código de los paquetes suelto en el runner: el mismo job recibe después el secreto de la sesión, y --with-deps instala como root lo que dice el paquete
>
> **Alternativas:**
> - playwright install --with-deps suelto en el runner, como decía el anexo de T-03
> - Que Menairos baje los navegadores sin ejecutar Playwright

Veredicto: aceptada

### T-12-D2

- Tarea: T-12 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** uv sync sigue como en la v3.1.1, aunque construya los paquetes que solo se publican como fuente; queda en abiertas.md (P2)
>
> **Motivo:** Un proyecto solo Python tiene que recibir lo mismo que antes, y --no-build impediría instalar el propio proyecto
>
> **Alternativas:**
> - Rechazar un uv.lock con paquetes sin wheel

Veredicto: aceptada

### T-12-D3

- Tarea: T-12 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Que «uv run npm» pase sin que npm esté permitido queda anotado, no se cierra (P3)
>
> **Motivo:** uv run lanza cualquier programa: denegar esa forma no contiene nada y cambiaría los permisos de un proyecto Python. Contiene el sandbox, sin red
>
> **Alternativas:**
> - Denegar uv run npm y uv run npx
> - Cambiar Bash(uv run *) por una lista de órdenes

Veredicto: aceptada

### T-12-D4

- Tarea: T-12 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** registry.npmjs.org es un error como dominio de documentación, en menairos.toml y en el manifiesto de una plantilla (P4)
>
> **Motivo:** Cada dominio abre la red de Bash hacia él, y T-03 decidió que el registro de npm siga cerrado
>
> **Alternativas:**
> - Fiarse de que nadie lo ponga

Veredicto: aceptada

### T-12-D6

- Tarea: T-12 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El gestor es de una lista cerrada, uv y npm, y cada uno tiene sus registros fijos. Los navegadores solo van con npm
>
> **Motivo:** Así es la CLI, y no cada plantilla, quien garantiza que npm no ejecuta los scripts de los paquetes
>
> **Alternativas:**
> - Que cada plantilla escriba su orden de instalación

Veredicto: aceptada

### T-12-D7

- Tarea: T-12 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Con npm, la instalación para si un paquete de package-lock.json no sale del registro con su huella ni del propio repo, o si hay un npm-shrinkwrap.json
>
> **Motivo:** Declarar el registro sin comprobarlo no serviría de nada, y npm leería el shrinkwrap en lugar del fichero comprobado
>
> **Alternativas:**
> - Declararlo y no comprobarlo, como con uv

Veredicto: aceptada

### T-13-D1

- Tarea: T-13 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** En manual y didáctico, menairos entorno repo deja una copia de cada plugin admitido en ~/.cache/menairos/terceros/<nombre>-<huella>/ y menairos contexto pone un --plugin-dir por cada uno en la orden de lanzar la sesión, según el modo efectivo de la tarea (P1)
>
> **Motivo:** settings.local.json no sirve en los worktrees ni distingue manual de didáctico, y dejarlo solo en Actions incumple las celdas de manual de la tabla
>
> **Alternativas:**
> - Escribir .claude/settings.local.json
> - Habilitarlos solo en Actions

Veredicto: aceptada

### T-13-D2

- Tarea: T-13 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Piden codigo_revisado los hooks (también los del frontmatter de cualquier .md), los servidores MCP y LSP, los monitores y allowed-tools en un frontmatter. dependencies y un settings.json en la raíz del plugin no se admiten nunca. Las órdenes !`…`, los bin/ y los subagentes cuentan como conocimiento: --comprobar dice los dos primeros (P2; bin/ cambió en T-13-D15)
>
> **Motivo:** Es lo que corre fuera del sandbox o amplía los permisos según la documentación de Claude Code (plugins, hooks, skills); las órdenes inyectadas y bin/ pasan por Bash y sus permisos, y los subagentes de un plugin ignoran hooks, mcpServers y permissionMode
>
> **Alternativas:**
> - Solo hooks y MCP, como nombra la especificación

Veredicto: aceptada

### T-13-D3

- Tarea: T-13 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Clave nueva ruta, obligatoria: la carpeta del plugin o de una skill suelta, con "." para la raíz. Una skill suelta se envuelve en un plugin que genera Menairos (plugin.json con su nombre y skills/<nombre>/) (P3)
>
> **Motivo:** Los dos plugins recomendados viven en repos con muchos; webapp-testing entra sin las otras skills de su repo
>
> **Alternativas:**
> - Un plugin por repo, sin ruta

Veredicto: aceptada

### T-13-D7

- Tarea: T-13 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** security-guidance: no usar; sus 43 reglas, como idea para revisor-pr, van a abiertas.md. typescript-lsp: no usar en este hito (P7)
>
> **Motivo:** Los hooks de security-guidance corren fuera del sandbox, instalan un paquete sin fijar y mandan el diff con el token OAuth; typescript-lsp lanza un binario global sin fijar fuera del sandbox, y en Actions el typecheck de la N1 ya lo cubre
>
> **Alternativas:**
> - Usar cualquiera de los dos con codigo_revisado
> - Adaptar security-guidance ya

Veredicto: aceptada

### T-13-D8

- Tarea: T-13 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** En local vale plugins_terceros de origin/main:menairos.toml; sin origin/main, el del disco con un aviso, y si el disco difiere de main, otro aviso (P9)
>
> **Motivo:** Solo main pasa por Pedro (menairos.toml es una ruta protegida): una rama no puede autorizar código con su codigo_revisado
>
> **Alternativas:**
> - Leer siempre el del disco

Veredicto: aceptada

### T-13-D9

- Tarea: T-13 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El commit tiene que ser antecesor de la rama por defecto del repo: lo comprueba git, sin token, con fetch --filter=tree:0 de HEAD y merge-base --is-ancestor. Si no lo es, el plugin queda sin poder obtener su commit (P10)
>
> **Motivo:** GitHub sirve por SHA los objetos de los forks desde el repo padre: sin esto, repo@sha podría ser código de un desconocido
>
> **Alternativas:**
> - Confiar en el SHA sin mirar la historia
> - Preguntarlo a la API con token

Veredicto: aceptada

### T-13-D15

- Tarea: T-13 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Los ejecutables de bin/ de un plugin piden codigo_revisado, como los hooks y MCP; en P2 solo se decían. Se mira sin mayúsculas (Bin/ también)
>
> **Motivo:** La revisión mostró que bin/ entra en el PATH de Bash: un bin/git suplantaría una orden permitida, y correría sin que el modelo lo eligiera. Ninguno de los dos plugins recomendados trae bin/
>
> **Alternativas:**
> - Dejarlo como en P2, solo dicho
> - Rechazar solo los nombres de órdenes permitidas

Veredicto: aceptada

### T-14-D1

- Tarea: T-14 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La plantilla usa Node 26, npm, TypeScript 7.0.2, Biome, Vite, Vitest y Playwright, y recomienda React con React Router en modo SPA (ADR 0036). Ninguna versión con menos de 7 días publicada
>
> **Motivo:** Node 26 es la LTS activa y npm es lo que instala T-12; typescript-eslint no admite TypeScript 7; el framework sale estático y encaja con un back en Python
>
> **Alternativas:**
> - Node 22 o 24, en mantenimiento
> - pnpm, que obliga a rehacer la instalación de T-12
> - ESLint con TypeScript 6
> - Next.js, SvelteKit, Nuxt o Astro

Veredicto: aceptada

### T-14-D2

- Tarea: T-14 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La sesión automática recibe el Node de .node-version desde la caché del runner: menairos sesion instalar lo copia a la carpeta de root de Menairos y lo pone en el PATH de los pasos siguientes. Si el runner no lo guarda, la sesión no empieza (P1)
>
> **Motivo:** No baja nada ni cambia sesion.yml, y un proyecto Python sigue igual. La caché está en /opt, donde Bash puede escribir, y un programa plantado en el PATH correría fuera del sandbox (T-06-D20 del H1)
>
> **Alternativas:**
> - Quedarse en Node 22, el del runner, sin soporte desde el 2027-04-30
> - Un paso setup-node en sesion.yml, que cambia los pasos de un proyecto Python
> - Poner en el PATH la carpeta de la caché, sin copiarla

Veredicto: aceptada

### T-14-D4

- Tarea: T-14 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Se deniegan publicar, borrar y ejecutar paquetes sin fijar, con todas las abreviaturas de npm y con uv run, y los otros gestores (pnpm, yarn, bun y corepack); añadir o actualizar dependencias pregunta (P3)
>
> **Motivo:** npm entiende «npm pu» como publish y «npm cr» como create. Sin preguntar, en modo auto una dependencia nueva podría entrar sin pasar por Pedro
>
> **Alternativas:**
> - Denegar solo los nombres completos
> - No decir nada de npm install, que el modo auto podría aprobar

Veredicto: aceptada

### T-14-D5

- Tarea: T-14 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Cómo se prepara cada plantilla sigue en tablas del código, no en el manifiesto: T-12-D6 manda sobre T-11-D1 del hito 0 (P4)
>
> **Motivo:** Así ninguna plantilla escribe la orden que instala sus paquetes
>
> **Alternativas:**
> - Pasar la preparación a una orden del manifiesto con la segunda plantilla de lenguaje, como decía T-11-D1

Veredicto: aceptada

### T-14-D6

- Tarea: T-14 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El proyecto inicial sale sin framework (P5)
>
> **Motivo:** diseno.md deja el framework a la especificación de cada proyecto. A cambio, añadirlo pasa por una persona: la sesión automática no instala dependencias nuevas
>
> **Alternativas:**
> - Traer ya React y React Router

Veredicto: aceptada

### T-14-D7

- Tarea: T-14 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Seis dominios de documentación: www.typescriptlang.org, vite.dev, vitest.dev, playwright.dev, biomejs.dev y developer.mozilla.org (P7)
>
> **Motivo:** Cada uno abre la red de Bash hacia él: solo documentación de lo que trae la plantilla. nodejs.org queda fuera porque sirve programas
>
> **Alternativas:**
> - Añadir nodejs.org y los de los frameworks

Veredicto: aceptada

### T-14-D8

- Tarea: T-14 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El código va en web/ y package.json en la raíz. Son suyas las extensiones de TypeScript y JavaScript, y no .json, .css ni .html
>
> **Motivo:** src/ y tests/ son de python-uv y T-12 busca el bloqueo en la raíz; la extensión gana a la carpeta, así que .json se llevaría los datos de los tests de Python
>
> **Alternativas:**
> - Usar src/, como es costumbre en la web
> - Todo el proyecto de npm dentro de web/

Veredicto: aceptada

### T-15-D1

- Tarea: T-15 · Decidida por: agente · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La regla de propiedad de T-10 del H0 no cambia (extensión y, si ninguna, carpeta): web/x.py es de python-uv y tests/x.ts de typescript-node. «Reclamado por dos» es que dos plantillas lo reclamen en el mismo nivel, la misma extensión o carpetas que se solapan, y «por ninguna», una ruta de tests sin dueña
>
> **Motivo:** Es lo único que la regla no puede decidir. T-14 se apoya en ella (la extensión gana a la carpeta) y la fija el test diferencial de la N1
>
> **Alternativas:**
> - Que una extensión de una plantilla dentro de la carpeta de otra sea un error

Veredicto: aceptada

### T-15-D4

- Tarea: T-15 · Decidida por: agente · Reversibilidad: reversible · Impacto: alto

> **Decisión:** entorno repo no instala las dependencias de npm: en real, el primer commit de un proyecto con los dos lenguajes necesita antes npm ci --ignore-scripts, porque python-uv instala el hook de pre-commit y los de typescript-node usan node_modules. Queda como límite hasta T-19
>
> **Motivo:** Instalar paquetes de npm en el portátil es lo que hace T-19, que es crítica por eso (V2-R-23)
>
> **Alternativas:**
> - Añadir npm ci a PREPARE en esta tarea

Veredicto: aceptada

### T-15-D6

- Tarea: T-15 · Decidida por: agente · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Los permisos no cambian de código: se prueba que las listas compuestas son la unión exacta y que, para cada orden, la decisión del proyecto es la más estricta de las plantillas (sin regla < permitir < preguntar < denegar), en .claude/settings.json y en los ajustes de la sesión de Actions, con las dos plantillas en los dos órdenes
>
> **Motivo:** Claude Code mira deny, ask y allow en ese orden, así que una unión no levanta ninguna denegación; faltaba la prueba con las dos plantillas reales
>
> **Alternativas:**
> - Comprobar solo que no se pierde ninguna denegación, como el test de T-14

Veredicto: aceptada

### T-16-D1

- Tarea: T-16 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Las capturas solo se hacen al cerrar el hito: captura(page, "nombre") solo escribe con MENAIROS_CAPTURAS, que pone menairos informe N (en local) o informe N --capturas (en la sesión de cerrar). Ninguna N1, N2, N3 ni CI hace capturas, y solo el PR de cierre lleva imágenes (P1)
>
> **Motivo:** Los criterios no dicen cuándo se hacen; así ningún PR de tarea sube imágenes al repo público
>
> **Alternativas:**
> - En cada N3 de tarea, con las imágenes en el PR de la tarea
> - Un paso aparte del workflow, fuera de la sesión

Veredicto: aceptada

### T-16-D2

- Tarea: T-16 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Solo se aceptan PNG, reconocidos por su firma y su estructura, nunca por la extensión; ni JPEG, ni WebP, ni SVG (P2)
>
> **Motivo:** Playwright hace PNG por defecto y no hace WebP; un JPEG trae APP0 y APP2, y un SVG es texto
>
> **Alternativas:**
> - PNG y JPEG
> - PNG, JPEG y WebP

Veredicto: aceptada

### T-16-D3

- Tarea: T-16 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Un PNG con cualquier bloque que no sea IHDR, IDAT seguidos e IEND se rechaza: no se limpia ni se rehace (P3)
>
> **Motivo:** Playwright solo escribe esos tres (medido), y lo que se publica es lo mismo que se validó
>
> **Alternativas:**
> - Quitar los bloques de texto y publicar el PNG rehecho

Veredicto: aceptada

### T-16-D9

- Tarea: T-16 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La rama de cierre solo puede tocar, commit a commit, el informe y el YAML del N.1 de su hito (y menairos.toml al corregir), como ficheros normales; si no, ruta-no-permitida y no se sube nada (P9)
>
> **Motivo:** Sin esa lista, el canal de las capturas se esquiva con cualquier otra ruta, y el push sube cada blob de la historia, no solo el último árbol
>
> **Alternativas:**
> - Mirar solo el diff neto
> - Mirar solo las imágenes

Veredicto: aceptada

### T-16-D10

- Tarea: T-16 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Las capturas no van en el bundle: el workflow las copia al artefacto y el publicador sube las válidas que enseña el informe en un commit suyo, con la identidad de la App y la fecha de la punta de la sesión, solo con cerrar (P10)
>
> **Motivo:** Es la única forma de que una captura rechazada no tumbe la entrega sin reescribir los commits de la sesión; con la fecha de la punta, publicar otra vez da el mismo commit
>
> **Alternativas:**
> - Que la sesión las commitee y el publicador valide el bundle
> - Rechazar la rama entera si una captura no vale

Veredicto: aceptada

### T-16-D11

- Tarea: T-16 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El navegador de los tests de la plantilla va por un proxy que no existe (127.0.0.1:9) con excepción solo para el servidor local, y el AGENTS.md de la plantilla dice que no se amplíe
>
> **Motivo:** Es lo que garantiza en la plantilla que las capturas solo enseñan la aplicación local; medido: otro puerto de loopback da ERR_PROXY_CONNECTION_FAILED
>
> **Alternativas:**
> - Solo la regla escrita en el AGENTS.md

Veredicto: aceptada

### T-16-D13

- Tarea: T-16 · Decidida por: agente · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La lista blanca deja pasar cualquier ruta que quede igual, modo y contenido, que en la base o en el main esperado
>
> **Motivo:** Así una corrección que trae main, o que parte del commit de capturas del publicador, no se rechaza, y no se publica nada nuevo; es la regla de session_bundle
>
> **Alternativas:**
> - Rechazar todo lo que no esté en la lista

Veredicto: aceptada

### T-17-D2

- Tarea: T-17 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Lector de npm: es nueva una dependencia de package.json (dependencies, devDependencies, optionalDependencies y peerDependencies) o un paquete de package-lock.json cuyo nombre o fuente no estaba. Fuente: el registro solo para un rango o una etiqueta, o para el tarball de ese mismo nombre y esa versión; si no, el texto entero. La versión no se compara: una subida del mismo paquete del registro pasa, como en Python (P3)
>
> **Motivo:** La spec pide que las de npm pasen por Pedro «igual que las de Python», que tampoco comparan la versión; mirar la fuente caza un alias, otra URL o un tarball de otro paquete
>
> **Alternativas:**
> - Comparar también la versión (cada subida, a Pedro)
> - Solo el nombre, sin la fuente

Veredicto: aceptada

### T-17-D3

- Tarea: T-17 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Con typescript-node quedan protegidos siempre, sin depender de dependencias_nuevas_pasan_por_pedro y sumados a rutas_protegidas (que no los puede quitar): .npmrc, .node-version y npm-shrinkwrap.json en cualquier carpeta, y las claves scripts, config, overrides, workspaces, packageManager, devEngines, engines, bundleDependencies y bundledDependencies de cada package.json, que salen como package.json[scripts]. Motivo rutas-protegidas (P1 y P2)
>
> **Motivo:** La spec las llama rutas protegidas: cambian qué se instala o se ejecuta fuera del sandbox (el CI, los hooks de Pedro); ante la duda, retener
>
> **Alternativas:**
> - Bajo dependencias_nuevas_pasan_por_pedro, como [tool.uv] en Python
> - Todo package.json como ruta protegida

Veredicto: aceptada

### T-17-D4

- Tarea: T-17 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Retiene como dependencias-ilegibles: JSON roto, claves repetidas, NaN, lockfileVersion distinto de 2 o 3, hasShrinkwrap, campos que no son objetos de textos, otras mayúsculas en el nombre, un enlace simbólico y, en la cabeza, un package.json o un package-lock.json que faltan en la raíz, aunque sea un package.json propio sin bloqueo (P9). El BOM se admite, como npm
>
> **Motivo:** Nota de Pedro: lo que no se pueda leer, o falte cuando debería estar, retiene. Un enlace simbólico da a git el texto de su destino, que elige la rama, mientras npm lo sigue (hallazgo de revisor-plan)
>
> **Alternativas:**
> - Dejar pasar un proyecto sin bloqueo

Veredicto: aceptada

### T-17-D5

- Tarea: T-17 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Protegidos también node_modules/ en cualquier carpeta (P11) y docs/specs/*/capturas/ (P6, la nota de T-16) en un proyecto con typescript-node
>
> **Motivo:** Un PR de tarea no debería traer ni lo uno ni lo otro: git pull escribe node_modules en la máquina de Pedro, y las capturas solo las sube el cierre, ya retenido siempre
>
> **Alternativas:**
> - No protegerlos

Veredicto: aceptada

### T-17-D7

- Tarea: T-17 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La lista para web va en plantilla.toml ([revision].web): la plantilla que la trae es web. menairos contexto la da en revision.lista_web, /revisar la copia al encargo solo si no está vacía y revisor-pr la aplica solo si el encargo la trae. Las rutas y claves protegidas van en pr_policy.py, junto a READERS (P5)
>
> **Motivo:** Lo decide la CLI y no el modelo, una plantilla web futura trae su lista y hay una sola definición de web para la revisión; las rutas son código de seguridad, como los lectores
>
> **Alternativas:**
> - Una constante en Python y «web» = instala navegadores, como en T-16
> - La lista siempre en revisor-pr.md, condicionada al stack

Veredicto: aceptada

### T-17-D9

- Tarea: T-17 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El hueco del enlace simbólico en Python (pyproject.toml o uv.lock como enlace a un nombre que es TOML válido) no se arregla en T-17: el anexo y el PR llevan el texto de un issue tipo:bug, que se arreglará fuera del YAML antes de publicar la v3.2.0 (P10)
>
> **Motivo:** Arreglarlo cambiaría el resultado de la v3.1.1, que la nota pide igual; es un hueco de seguridad de politica que afecta hoy a los proyectos Python
>
> **Alternativas:**
> - Cerrarlo en T-17, como excepción a la nota 4

Veredicto: aceptada

### T-17-D13

- Tarea: T-17 · Decidida por: agente · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Una clave protegida de package.json retiene también cuando el PR la quita, no solo cuando está en la cabeza y cambia; y .nvmrc, .tool-versions, mise.toml, .mise.toml y la clave volta quedan protegidos como .node-version (hallazgos de /code-review)
>
> **Motivo:** Sin overrides vuelve una versión parcheada desde el mismo registro, con el mismo nombre y la misma fuente; sin engines, Node se suelta. Esos ficheros y volta eligen el Node de la máquina de Pedro, fuera del sandbox
>
> **Alternativas:**
> - Quitarla no añade nada, como [tool.uv] en Python (lo que decía el plan)
> - Proteger solo .node-version

Veredicto: aceptada

### T-17-D14

- Tarea: T-17 · Decidida por: agente · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Un package.json o un package-lock.json con más de 64 niveles de objetos y listas es ilegible: la profundidad se cuenta en el texto, sin los textos entre comillas, antes de parsear (pr_policy.JSON_MAX_DEPTH)
>
> **Motivo:** En Python 3.14, json corta la recursión según la pila de C que queda: 100 000 niveles eran ilegibles con 8 MiB de pila y se leían en el runner, donde el PR quedaba retenido solo por rutas-protegidas (CI de #181). Con el tope, lo ilegible es lo mismo en todas partes
>
> **Alternativas:**
> - Subir la pila o el límite de recursión de Python
> - Dejar que decida json en cada máquina

Veredicto: aceptada

### T-18-D4

- Tarea: T-18 · Decidida por: agente · Reversibilidad: reversible · Impacto: bajo · Marcada por el revisor

> **Decisión:** Cada cosa va en su fase y su documento: el framework en la fase 4 (diseno.md §Stack y su ADR), el contrato de la API y el aspecto en la fase 5 (diseno.md §Componentes), y las pantallas, los flujos y la tabla de estados de cada página en la fase 8 (hito-N.md); producto.md no se toca
>
> **Motivo:** Las fases de producto (1 a 3) se cierran antes de saber el stack, y reabrirlas por lo web rompería el bloque; la regla 1 de reglas.md admite lo que ve el usuario y los contratos en diseno.md, y lo que comparten las tareas en hito-N.md. La tabla de estados va en hito-N.md porque E17 la mira ahí y los criterios de las tareas la citan
>
> **Alternativas:**
> - Pantallas y flujos en producto.md §Casos de uso (el stack aún no se conoce al cerrar la fase 2, y habría que reabrirla)
> - Todo lo web en la fase 8 (el contrato de la API es una decisión de arquitectura que condiciona las tareas y va con la fase 5)

Veredicto: aceptada

### T-19-D2

- Tarea: T-19 · Decidida por: agente · Reversibilidad: reversible · Impacto: alto

> **Decisión:** En local, npm ci es la misma orden que en Actions (sin scripts de los paquetes, sin shell y sin git) y antes pasan las mismas comprobaciones del bloqueo (origen en el registro, huella sha512, sin npm-shrinkwrap.json, playwright-core si hay navegadores), reutilizadas de session_install. Antes se mira además el Node de .node-version, porque el engine-strict de la plantilla lo puede quitar el proyecto
>
> **Motivo:** Una sola forma de instalar desde el bloqueo, en los tres sitios, y lo que Actions rechaza no entra en el portátil por otra vía. Sin la capa local, entorno repo no comprobaría Node (revisor-plan)
>
> **Alternativas:**
> - npm ci --ignore-scripts a secas, como el CI de la plantilla (deja pasar el prepare de una dependencia de git)
> - Sin comprobar el bloqueo en local (un bloqueo que Actions rechaza se instalaría en el portátil)

Veredicto: aceptada

### T-19-D3

- Tarea: T-19 · Decidida por: agente · Reversibilidad: reversible · Impacto: alto · Marcada por el revisor

> **Decisión:** Los navegadores en local los instala el instalador de Playwright (node node_modules/playwright-core/cli.js install <navegadores del manifiesto>), solo si faltan, nunca con --with-deps y sin bubblewrap. Están cuando su carpeta de Playwright tiene INSTALLATION_COMPLETE y DEPENDENCIES_VALIDATED; la carpeta se calcula como Playwright (PLAYWRIGHT_BROWSERS_PATH o npm_config_playwright_browsers_path, XDG_CACHE_HOME o ~/.cache) y las variables las da System.getenv. Con PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS (o su npm_config_ en minúsculas) basta la primera marca; «false», «0» o vacía cuentan como sin poner
>
> **Motivo:** El motivo de encerrarlo en Actions (T-12-D1) es que el mismo job recibe después el secreto de la sesión. En el portátil, la N3 ya ejecuta ese código sin encerrar (playwright test), y confined exige un Node en /usr, que con nvm no está. Las marcas son lo que Playwright mira para no volver a descargar; las variables por System hacen que ningún test escriba en la caché real
>
> **Alternativas:**
> - Encerrarlo en bubblewrap también en local (pide bwrap y un Node en /usr en el portátil, y no protege nada que la N3 no ejecute ya)
> - Lanzar siempre el instalador (más código de terceros en cada ejecución)
> - Leer el aviso del instalador en vez de las marcas (depende de un texto que puede cambiar)

Veredicto: aceptada

### T-19-D7

- Tarea: T-19 · Decidida por: agente · Reversibilidad: reversible · Impacto: bajo · Marcada por el revisor

> **Decisión:** El script de la nube gana un bloque, solo con una plantilla que instala con npm, antes de gh: busca el clon como uv sync y lanza la misma orden npm ci. Sin clon, sin package-lock.json o con npm-shrinkwrap.json, avisa y no lanza npm; un fallo es un aviso. No instala navegadores ni comprueba el origen del bloqueo. Sin web, el script es byte a byte el de antes (una copia congelada lo vigila)
>
> **Motivo:** Es lo que pide la especificación, con la forma de uv sync, que ya era un aviso. Los navegadores están «sin verificar» en la nube (diseno.md). Comprobar el bloqueo pediría una orden nueva de la CLI; sin scripts ni git, npm ci no ejecuta nada al instalar
>
> **Alternativas:**
> - Una variable nueva en la cabecera para todos los proyectos (cambiaría el script de un proyecto sin web)
> - Comprobar el bloqueo con una orden nueva de la CLI antes de npm ci (fuera del alcance de la tarea)
> - Que un fallo de npm ci haga salir al script con 1 (un proyecto sin red al registro no podría ni abrir la sesión)

Veredicto: aceptada

### T-21-D1

- Tarea: T-21 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Los workflows finos, la CLI y el plugin de la demo, fijados a 37c8b1e (cabeza de main, con #186, #187 y #188 debajo); la CLI en una carpeta aparte y un lanzador que apaga el plugin del marketplace solo en esa sesión (P1 y P2)
>
> **Motivo:** Un commit de main no se pierde al borrar ramas (lo que pasó en el H1), y lo que cambia T-21 no toca nada que corra en la demo; la CLI aparte no toca el menairos de Pedro
>
> **Alternativas:**
> - Fijarla a la rama de T-21 (se pierde al fusionar por squash)
> - Reinstalar el menairos global de Pedro

Veredicto: aceptada

### T-21-D2

- Tarea: T-21 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Las actas van en docs/specs/hito-2/actas/<paso>.md, con cabecera YAML (paso, fecha, commit de la demo, commit de Menairos, resultado y enlaces); la comprobación contra la demo se pide con la opción de pytest --contra-la-demo y ningún token o variable la lanza (P4 y P5)
>
> **Motivo:** Una opción solo la pone quien lanza las pruebas a propósito; una variable o un token pueden estar puestos sin querer, también en el cierre en Actions
>
> **Alternativas:**
> - Una variable de entorno, como MENAIROS_PRUEBAS_EXTERNAS del H1

Veredicto: aceptada

### T-21-D5

- Tarea: T-21 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La repetición del bucle que pedía el fallo del solucionador (el hallazgo sembrado de Pedro, V1-R-11, lo resolvió él) se sustituye por un test automático en el propio arreglo (#191); el acta de bucle sale «sustituida», con el test que la sustituye, que en local tiene que existir en el repo
>
> **Motivo:** Un test del arreglo comprueba lo mismo cada vez y no gasta otra validación de la demo; el acta dice que el primer intento falló
>
> **Alternativas:**
> - Repetir la prueba del bucle en la demo con una siembra nueva y otra referencia
> - Dejar el acta como «falla»

Veredicto: aceptada

### T-21-D7

- Tarea: T-21 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Los dos resultados nuevos de las actas valen cada uno en un solo paso («sustituida» en bucle y «sin-probar» en plugins), llevan enlaces de la demo como «pasa» y pasan en local diciendo qué son (P16); la tabla de «La demo» de hito-2.md no se toca: las dos filas van en los tests y en el anexo
>
> **Motivo:** Un resultado que valiera en cualquier paso dejaría pasar un paso sin comprobar; la especificación es de Pedro
>
> **Alternativas:**
> - Sin enlace en «sin-probar», como «no-aplica»

Veredicto: aceptada

### T-21-D8

- Tarea: T-21 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La evidencia de la preparación y la pausa va en un issue de la demo abierto después, que dice que está reconstruido: un comentario por momento, con la hora y su fuente (la API de GitHub o el registro de Pedro), sin valores de secretos (P12)
>
> **Motivo:** El agente no abrió el issue mientras se preparaba el entorno; reconstruido y dicho así, cada momento queda enlazable sin hacerlo pasar por lo que no fue
>
> **Alternativas:**
> - Dejar entorno y pausa sin evidencia en un issue

Veredicto: aceptada

### T-21-D13

- Tarea: T-21 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La prueba real del #201 en menairos-prueba (la matriz sobre un reutilizable, el commit vacío de la App y la cadena push, seguimiento y despertar) es condición para cerrar el H2: /cerrar-hito 2 --aprobar no se lanza hasta que su acta salga bien. Va en el «Pendiente» del PR de T-21
>
> **Motivo:** Lo nuevo del #201 no se ha probado contra GitHub, y las dos pruebas tocarían a la vez la pausa, los hitos y las ramas de menairos-prueba
>
> **Alternativas:**
> - Publicar la v3.2.0 y probarlo en el piloto

Veredicto: aceptada

### T-21-D15

- Tarea: T-21 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Sin ensayo de cierre --seco en menairos-prueba (cambia P3): el criterio 6 lo cubre menairos cierre 2 --seco real, sobre el informe del H2 que prepara la v3.1.1, que solo lee y se lanza antes de /cerrar-hito 2 --aprobar; si falla, se arregla con un PR antes de --aprobar
>
> **Motivo:** El ensayo duplica el cierre real y costaba más de una hora y cinco pasos de Pedro
>
> **Alternativas:**
> - El ensayo en menairos-prueba con un hito 4 sintético y los finos en la v3.1.1 (P3 a)
> - Un informe de la v3.1.1 en local, sin sesión (P3 b)

Veredicto: aceptada

## Validación funcional

El agente ha ejecutado cada ✅: `[x]` es que su orden pasó. Las 👁 son tuyas: marca `[x]` lo que funciona (con un matiz, añade `nota: …` detrás), o cambia `[ ]` por `[!]` y añade `fallo: …` con lo que has visto.

En el PR de cierre de Actions, marca cada ✅ por su id en tu «Request changes»: `V2: al siguiente hito` para una que falla, y `V3: relanzar`, `V3: pasa` o `V3: falla` para una no-ejecutada.

- [x] 👁 `/preparar-entorno` para y dice a Pedro lo que le toca: él instala la App y pone los dos secretos y la variable. nota: en la demo, con el orden corregido después en el #199 (#194): primero entorno github, y la App y los secretos tras su 422.
- [x] ✅ `/preparar-entorno` en automático con las tres plantillas: la App antes del ruleset, los secretos pedidos y `--comprobar` en verde — `uv run pytest tests/demo/test_h2_entorno.py`
  Comprobación `V1`: pasa <!-- menairos:comprobacion id=V1 resultado=pasa -->
- [x] 👁 `/crear-spec` propone las respuestas en bloque. Entre esto y el informe, Pedro dedica 45 minutos como mucho. nota: 26 min 38 s según el anexo de T-21, con ayuda del chat.
- [x] ✅ `/validar-spec` termina solo, con un informe único e ids con prefijo; el hallazgo de Pedro sembrado le llega sin que lo resuelva el solucionador — `uv run pytest tests/demo/test_h2_bucle.py`
  Comprobación `V2`: pasa <!-- menairos:comprobacion id=V2 resultado=pasa -->
- [x] 👁 Pedro responde en bloque y revoca una decisión; la pasada revisa solo lo cambiado, y Pedro da su OK para publicar.
- [x] ✅ La primera publicación deja la pausa puesta y ninguna tarea arranca hasta que Pedro lanza el orquestador; se comprueba con lo que queda en GitHub, también después de quitarla — `uv run pytest tests/demo/test_h2_pausa.py`
  Comprobación `V3`: pasa <!-- menairos:comprobacion id=V3 resultado=pasa -->
- [x] 👁 Pedro quita la pausa y lanza el orquestador.
- [x] ✅ El hito se construye en automático: la N3 de los dos lenguajes y los tests con navegador pasan en la sesión — `uv run pytest tests/demo/test_h2_automatico.py`
  Comprobación `V4`: pasa <!-- menairos:comprobacion id=V4 resultado=pasa -->
- [x] ✅ Si Docker entra, el back usa una base de datos con Docker en el CI y en la sesión; si no, el acta dice que no aplica — `uv run pytest tests/demo/test_h2_servicios.py`
  Comprobación `V5`: pasa <!-- menairos:comprobacion id=V5 resultado=pasa -->
- [x] ✅ Ningún run en rojo por turnos con la tarea entregada, las denegaciones con su orden y las métricas del PR completas — `uv run pytest tests/demo/test_h2_heredados.py`
  Comprobación `V6`: pasa <!-- menairos:comprobacion id=V6 resultado=pasa -->
- [x] ✅ `frontend-design` llega a la sesión, fijado a su commit — `uv run pytest tests/demo/test_h2_plugins.py`
  Comprobación `V7`: pasa <!-- menairos:comprobacion id=V7 resultado=pasa -->
- [x] ✅ El informe de cierre de la demo trae las métricas de la especificación y capturas de la web — `uv run pytest tests/demo/test_h2_cierre.py`
  Comprobación `V8`: pasa <!-- menairos:comprobacion id=V8 resultado=pasa -->
- [x] 👁 Pedro abre la web en su máquina, tras arrancar los servicios si Docker entra, y funciona como dicen las capturas. Después cierra el hito de la demo con `--aprobar`.

## Métricas

21 tareas; 20 con PR, de ellos 20 fusionados. PR descartados por su autor o su rama: 0.

| Tarea | PR | Estado | Abierto → fusionado | Plan aprobado | N3 | Rondas | Ajustes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| T-01 | [#162](https://github.com/pdromer0/menairos/pull/162) | fusionado | 1:23:54 | 2026-12-19T18:25:16Z | 397 s | 0 | no |
| T-02 | [#174](https://github.com/pdromer0/menairos/pull/174) | fusionado | 0:15:31 | 2026-12-20T19:02:04Z | 595.418 s | 0 | no |
| T-03 | [#166](https://github.com/pdromer0/menairos/pull/166) | fusionado | 0:04:43 | 2026-12-19T22:41:47Z | 4 min 27 s | 0 | no |
| T-04 | [#159](https://github.com/pdromer0/menairos/pull/159) | fusionado | 0:06:41 | sin dato | sin dato | 0 | no |
| T-05 | [#163](https://github.com/pdromer0/menairos/pull/163) | fusionado | 1:37:43 | sin dato | 287 s | 0 | sí |
| T-06 | [#164](https://github.com/pdromer0/menairos/pull/164) | fusionado | 9:37:59 | sin dato | 204 s | 0 | sí |
| T-07 | [#167](https://github.com/pdromer0/menairos/pull/167) | fusionado | 0:37:19 | sin dato | 260 s | 0 | sí |
| T-08 | [#168](https://github.com/pdromer0/menairos/pull/168) | fusionado | 0:06:34 | 2026-12-20T10:39:12Z | 228 s | 0 | no |
| T-09 | [#165](https://github.com/pdromer0/menairos/pull/165) | fusionado | 0:05:29 | 2026-12-20T05:40:32Z | ilegible | 0 | no |
| T-10 | [#170](https://github.com/pdromer0/menairos/pull/170) | fusionado | 0:32:41 | ilegible | 290 s | 0 | sí |
| T-11 | [#172](https://github.com/pdromer0/menairos/pull/172) | fusionado | 0:07:27 | 2026-12-20T19:32:42Z | 214 s | 0 | no |
| T-12 | [#169](https://github.com/pdromer0/menairos/pull/169) | fusionado | 1:23:55 | 2026-12-20T10:34:02Z | 6 min 37 s | 0 | no |
| T-13 | [#183](https://github.com/pdromer0/menairos/pull/183) | fusionado | 1:09:07 | 2026-12-21T10:23:23Z | 683 s (11 min 23 s) | 0 | sí |
| T-14 | [#173](https://github.com/pdromer0/menairos/pull/173) | fusionado | 1:38:04 | 2026-12-20T19:24:57Z | 4 min 56 s | 0 | no |
| T-15 | [#176](https://github.com/pdromer0/menairos/pull/176) | fusionado | 10:12:22 | 2026-12-20T22:28:28Z | 395 s | 0 | sí |
| T-16 | [#178](https://github.com/pdromer0/menairos/pull/178) | fusionado | 8:32:45 | 2026-12-20T23:12:11Z | 6 min 53 s | 0 | sí |
| T-17 | [#181](https://github.com/pdromer0/menairos/pull/181) | fusionado | 0:41:39 | 2026-12-21T10:23:19Z | ilegible | 0 | sí |
| T-18 | [#179](https://github.com/pdromer0/menairos/pull/179) | fusionado | 0:05:29 | 2026-12-21T00:36:40Z | 374 s | 0 | no |
| T-19 | [#180](https://github.com/pdromer0/menairos/pull/180) | fusionado | 2:55:49 | 2026-12-21T09:19:32Z | 371 s | 0 | no |
| T-20 | sin PR | — | — | — | — | — | — |
| T-21 | [#202](https://github.com/pdromer0/menairos/pull/202) | fusionado | 0:16:39 | 2026-12-21T15:25:00Z | ilegible | 0 | no |

## Consumo y guardarraíles

41 sesiones con métricas (41 de las tareas); duración 10:11:33 y 3332 turnos, sin dato en 0 y 0.

| Tarea | Papel | Intento | Ejecución | Duración | Turnos |
| --- | --- | --- | --- | --- | --- |
| T-04 | implementar | 1 | 50521445854 | 0:19:12 | 123 |
| T-05 | implementar | 1 | 50539347833 | 0:29:01 | 215 |
| T-05 | revisar | 1 | 50542532863 | 0:05:17 | 13 |
| T-05 | corregir | 1 | 50543206577 | 0:10:14 | 50 |
| T-05 | corregir | 1 | 50547549393 | 0:14:02 | 90 |
| T-05 | revisar | 1 | 50549178050 | 0:03:46 | 12 |
| T-05 | revisar | 1 | 50549719676 | 0:03:59 | 11 |
| T-05 | corregir | 1 | 50550249914 | 0:12:08 | 84 |
| T-05 | revisar | 1 | 50551660522 | 0:03:55 | 11 |
| T-06 | implementar | 1 | 50548186715 | 0:47:00 | 227 |
| T-06 | revisar | 1 | 50553080963 | 0:05:04 | 12 |
| T-06 | corregir | 1 | 50553722628 | 0:02:36 | 31 |
| T-06 | corregir | 1 | 50601442430 | 0:19:43 | 139 |
| T-06 | revisar | 1 | 50603505208 | 0:04:05 | 11 |
| T-06 | revisar | 1 | 50604080829 | 0:03:39 | 9 |
| T-07 | implementar | 1 | 50604734765 | 0:53:43 | 287 |
| T-07 | revisar | 1 | 50610194606 | 0:07:11 | 12 |
| T-07 | corregir | 1 | 50611074721 | 0:19:01 | 152 |
| T-07 | revisar | 1 | 50613140333 | 0:05:01 | 11 |
| T-08 | implementar | 1 | 50613844150 | 0:41:53 | 397 |
| T-08 | revisar | 1 | 50618191944 | 0:05:07 | 10 |
| T-09 | implementar | 1 | 50585536094 | 0:17:29 | 128 |
| T-09 | revisar | 1 | 50587239553 | 0:03:40 | 11 |
| T-10 | implementar | 1 | 50618817263 | 0:39:26 | 218 |
| T-10 | revisar | 1 | 50622997433 | 0:04:07 | 10 |
| T-10 | corregir | 1 | 50623552278 | 0:18:06 | 134 |
| T-10 | revisar | 1 | 50625631558 | 0:05:32 | 12 |
| T-11 | implementar | 1 | 50669352718 | 0:25:51 | 196 |
| T-11 | revisar | 1 | 50672468245 | 0:05:32 | 11 |
| T-15 | implementar | 1 | 50686452435 | 0:52:13 | 170 |
| T-15 | revisar | 1 | 50692433472 | 0:03:07 | 10 |
| T-15 | revisar | 1 | 50693359363 | 0:02:31 | 11 |
| T-15 | corregir | 1 | 50759626243 | 0:19:16 | 48 |
| T-15 | revisar | 1 | 50762993269 | 0:02:29 | 13 |
| T-15 | revisar | 1 | 50767159977 | 0:03:02 | 10 |
| T-18 | implementar | 1 | 50701403809 | 0:20:00 | 135 |
| T-18 | revisar | 1 | 50703901817 | 0:03:12 | 9 |
| T-19 | implementar | 1 | 50764776751 | 0:57:16 | 265 |
| T-19 | revisar | 1 | 50775074566 | 0:05:33 | 12 |
| T-19 | revisar | 1 | 50798975439 | 0:03:20 | 11 |
| T-19 | revisar | 1 | 50803314598 | 0:03:53 | 11 |

**Tokens por modelo**

| Modelo | Entrada | Salida | Caché leída | Caché creada |
| --- | --- | --- | --- | --- |
| `claude-opus-5-5` | 14316 | 1860248 | 244181123 | 7154773 |
| `claude-sonnet-5-5` | 6410 | 822055 | 148780178 | 2352283 |

**Disparos de las sesiones**

- T-05 · revisar · intento 1: `tarea-sesiones` · 8 de 8
- T-06 · implementar · intento 1: `sesion-turnos` · 227 de 275
- T-07 · implementar · intento 1: `sesion-turnos` · 287 de 275
- T-08 · implementar · intento 1: `sesion-turnos` · 397 de 275
- T-19 · implementar · intento 1: `sesion-turnos` · 265 de 275

**Denegaciones**

`Bash` 217, `Write` 1

**Presupuesto del día**

- 2026-12-20: agotado
- 2026-12-20: cerca del tope

**Hito**

Sin disparo: 41 sesiones de las tareas.

## Desviaciones y pendientes

**T-01 · Pendiente**

> Nada de la tarea. La v3.1.1 rechaza `sesion.dominios_documentacion`: `menairos.toml` de este repo no la
> lleva hasta la versión siguiente.

**T-02 · Pendiente**

> El PR ya está abierto y este refuerzo se sube a la misma rama por petición de Pedro. No se ponen
> etiquetas ni se abre otro PR. La revisión y la fusión siguen a cargo de Pedro.

**T-04 · Pendiente**

> La decisión de Pedro sobre la N3 (criterio 5): pasar el resto del hito a mano, con la N3 en verde en
> local, o arreglar el entorno de la sesión. Hasta entonces no se lanza otra tarea automática.

**T-05 · Pendiente**

> - T-07 y T-08 conectan `start_validation`, `apply` y `finish_validation` a órdenes de la CLI; hasta
>   entonces solo se usan desde la biblioteca.
> - Este repo ya tiene `revision-hito-2-anterior.md` (la V1 a mano): una validación nueva del hito 2 se
>   rechaza hasta que Pedro la mueva a mano (T-05-D9, su respuesta al escalado).
> - Un hallazgo no admite una línea suelta que empiece por `**Etiqueta:**` ni listas dentro de un campo, salvo
>   las opciones: el escritor no las genera, pero quien lo edite a mano lo verá en E15.

**T-09 · Pendiente**

> - La prueba real del modelo (que el bloque produzca una lista única, no cierre con algo pendiente y se
>   reanude a mitad) es el paso 👁 de la demo: aquí solo hay tests sobre el texto.
> - Las marcas de hora de cada bloque que pide el tiempo de Pedro son de T-11 y la parte web, de T-18.

**T-06 · Pendiente**

> La prueba de verdad, con un revisor y una especificación reales, es la de T-21.

**T-07 · Pendiente**

> La prueba con un revisor y un solucionador reales es la de T-21.

## Disparadores del método

Estado de cada módulo en `menairos.toml` y su disparador escrito. Los disparadores se evalúan a mano.

| Módulo | Estado | Disparador | Evaluación |
| --- | --- | --- | --- |
| revisor_plan | activo | sin disparador definido | a mano |
| mutante | inactivo | más de 2 versiones incorrectas por tarea, o el árbol se ensucia (5.7) | a mano |
| orquestador | inactivo | sin disparador definido | a mano |
| auto_merge | inactivo | sin disparador definido | a mano |

## Ajustes propuestos

Los propone un script sin modelo. Acepta o rechaza cada uno en tu «Request changes» del PR de cierre (`A1: acepto`, `A2: rechazo`): el que no cites queda rechazado, y los aceptados se escriben en `menairos.toml`.

- `A1` · `autonomia.criticas_pasan_por_pedro` = false · no aplicable en el piloto <!-- menairos:ajuste id=A1 clave=autonomia.criticas_pasan_por_pedro valor=false nota=piloto -->
- `A2` · `guardarrailes.max_turnos.implementacion` = 452 <!-- menairos:ajuste id=A2 clave=guardarrailes.max_turnos.implementacion valor=452 -->
- `A3` · `guardarrailes.max_turnos.revision` = 16 <!-- menairos:ajuste id=A3 clave=guardarrailes.max_turnos.revision valor=16 -->
- `A4` · `guardarrailes.timeout_min.implementacion` = 65 <!-- menairos:ajuste id=A4 clave=guardarrailes.timeout_min.implementacion valor=65 -->
- `A5` · `guardarrailes.timeout_min.revision` = 10 <!-- menairos:ajuste id=A5 clave=guardarrailes.timeout_min.revision valor=10 -->
- `A6` · `guardarrailes.sesiones_por_tarea` = 10 <!-- menairos:ajuste id=A6 clave=guardarrailes.sesiones_por_tarea valor=10 -->

## Lecciones del método

Cambia «Ninguna.» por una lista, con un elemento `- …` por lección sobre Menairos: `menairos cierre --aprobar` abre un issue por cada una en el repo de Menairos.

- El informe de cierre marca «pasa» en una ✅ cuyo acta dice «sustituida» o «sin-probar» (V2 y V7 del H2): parece probado lo que no lo está, como que frontend-design llega a la sesión.
- El commit que hace menairos cierre --aprobar en la rama de cierre invalida siempre la aprobación de Pedro (aprobado-pedro va con la cabeza), y hay que volver a ponerla y repetir.
- Un fallo pasajero de la API de GitHub (un 503) en politica o en revisar deja el PR parado hasta el repaso: no es un check ausente, sino uno en rojo o sin sesión, y nada lo reintenta antes.
- La skill /validar-spec está en 9 925 de 10 000 caracteres: cualquier añadido tiene que quitar algo o partirla.
