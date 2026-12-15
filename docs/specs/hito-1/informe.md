# Informe del hito 1

<!-- Lo genera `menairos informe 1`. Marca tus veredictos aquí mismo (6.2); `menairos cierre --aprobar` los lee. -->

Cambia `Versión: pendiente` por la versión que se publica (`X.Y.Z`): la etiqueta y la Release serán `vX.Y.Z`.

Versión: 3.1.0

## Decisiones marcadas

353 decisiones en el hito (265 de Pedro, 88 del agente); 136 marcadas, difíciles de revertir o de impacto alto.

Cambia cada `Veredicto: pendiente` por `aceptada`, `corregir` o `elevar-a-adr`.

### T-01-D1

- Tarea: T-01 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** diseno.md lleva los siete encabezados de la plantilla, sin números y en su orden; Contratos pasa a Datos, Flujos a un apartado de Componentes, Calidad a un apartado de Stack y la sección de ADRs a la cabecera
>
> **Motivo:** Son los que comprueba check_phase en las fases 4 a 6, y la plantilla dice que los encabezados son fijos
>
> **Alternativas:**
> - Calidad como sección propia, fuera de la plantilla
> - Conservar los números en los encabezados (check_phase no los acepta)

Veredicto: aceptada

### T-02-D3

- Tarea: T-02 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** cierre --aprobar compara la etiqueta (v + versión del informe) con la versión de pyproject.toml ([project].version) y de plugin/.claude-plugin/plugin.json y .claude-plugin/plugin.json, solo de los que existan en el commit del cierre. Uno que existe sin versión (pyproject dinámico, plugin.json anterior a la 3.0.0) se salta y el paso lo dice; uno ilegible para (version-ilegible) y uno distinto también (version-distinta), sin escribir nada (P2)
>
> **Motivo:** Es el criterio y la decisión de la 2.ª validación (R-09, la demo y el piloto no tienen plugin.json). Un plugin.json en la raíz es la ruta estándar de un repo que es un plugin. Ignorar un fichero roto dejaría pasar justo lo que la comprobación quiere evitar. menairos.toml no se compara, porque en un proyecto lleva la versión de Menairos, no la suya
>
> **Alternativas:**
> - Solo la ruta de Menairos, y cualquier otro caso para
> - Comparar también menairos.toml
> - Ignorar un fichero ilegible

Veredicto: aceptada

### T-03-D1

- Tarea: T-03 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** is_trusted recibe el objeto de GitHub entero (issue, comentario, PR o revisión) y el dueño, no el usuario. Los 13 usos de task_context, publisher, synchronization, milestone_metrics, milestone_closing y closing_issues pasan el objeto
>
> **Motivo:** performed_via_github_app está en el comentario o el issue, no en el usuario. Con el objeto ningún llamador puede olvidar el segundo id, y si alguien pasa el usuario sale False (falla cerrado)
>
> **Alternativas:**
> - is_trusted(user, owner, via=None), con performed_via_github_app aparte
> - Mantener la firma y mirar solo user.id

Veredicto: aceptada

### T-03-D2

- Tarea: T-03 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** is_app(item) acepta a la App solo si user.login es ASCII y en minúsculas es menairos-agente[bot], user.type es Bot, y user.id es 362780672 o performed_via_github_app.id es 5980951. Los ids solo valen como enteros (type is int): True, "362780672" o 362780672.0 no. El dueño no cambia (login entero, ASCII, tipo User)
>
> **Motivo:** Es el «o» de hito-1.md 1.3. El nombre de una App borrada lo puede tomar otra, con el mismo login y otro id. Los PR y las revisiones no traen performed_via_github_app, y les basta user.id
>
> **Alternativas:**
> - Exigir los dos ids (un PR de la App no pasaría)
> - Comparar los ids con == (362780672.0 pasaría)

Veredicto: aceptada

### T-03-D3

- Tarea: T-03 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Los ids son constantes de src/menairos/environment/github_settings.py (APP_ID 5980951 y APP_BOT_ID 362780672, vistos en T-26), junto a APP_NAME, con su test. Ninguna función ni orden de la CLI recibe un id (P1)
>
> **Motivo:** El nombre de una App es único en GitHub y APP_NAME ya es constante. contexto lee menairos.toml del disco, así que una sesión que editara su copia podría ampliar el filtro
>
> **Alternativas:**
> - Campos de menairos.toml validados por el esquema

Veredicto: aceptada

### T-03-D4

- Tarea: T-03 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** menairos contexto cuenta en ignorados, como uno ajeno, cada comentario de la App cuya primera línea no es su marca (app_comments.read_mark). La marca no se compara con la tarea ni el hito del issue. Al dueño no se le pide, y el cuerpo de un issue de la App tampoco la necesita. La forma de la salida no cambia
>
> **Motivo:** Es lo que piden hito-1.md 1.3 y 1.8, que hablan de comentarios. Solo el publicador escribe como la App, y valida antes sus entradas contra la marca del issue
>
> **Alternativas:**
> - Exigir que la marca sea de la tarea y el hito del issue
> - Pedir marca también al cuerpo de los issues de la App

Veredicto: aceptada

### T-04-D1

- Tarea: T-04 · Decidida por: pedro · Reversibilidad: dificil · Impacto: alto

> **Decisión:** El esquema describe el fichero final que recibe el publicador (metricas obligatoria y revision.sha obligatorio en revision); `menairos salida validar --sesion` valida el fichero del modelo, que no puede traer esos dos campos. El paso que los completa, en un fichero aparte que es el único que sube el artefacto, es de T-06 y T-08 (anexo)
>
> **Motivo:** El sha y el consumo los pone el workflow (§1.4 y §4.2); así un valor escrito por el modelo nunca llega al publicador, ni siquiera si falla el paso que completa
>
> **Alternativas:**
> - Que T-04 traiga también `menairos salida completar` (sin execution_file ni sha reales, solo tendría dobles)
> - Que el workflow sobrescriba los campos sin rechazar el fichero del modelo que los trae

Veredicto: aceptada

### T-04-D2

- Tarea: T-04 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** metricas la escribe entera el workflow, es un objeto o null (sin dato) y lleva duracion_ms, turnos y modelos (modelo y cuatro cuentas de tokens), con los nombres de SDKResultMessage y ModelUsage del Agent SDK
>
> **Motivo:** El modelo no tiene métricas fiables; las del PR (plan aprobado y N3) van en pr.cuerpo. §4.5 pide «sin dato» sin inventar. T-15 puede añadir campos opcionales sin romper nada
>
> **Alternativas:**
> - Dejar la forma de metricas para T-15 (el esquema no admite objetos sin additionalProperties false)
> - Métricas escritas por el modelo además del consumo

Veredicto: aceptada

### T-04-D4

- Tarea: T-04 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El esquema no rechaza la marca de la App (`<!-- menairos…`) en los textos del modelo; la neutraliza el publicador en lo que publica (anexo, «Para T-05»)
>
> **Motivo:** El formato de la marca lo fija T-03, que no está en main, y el falso positivo invalidaría cualquier plan que hable de las marcas, también los del propio Menairos
>
> **Alternativas:**
> - Rechazar `<!--\s*menairos` sin distinguir mayúsculas en todos los textos del modelo

Veredicto: aceptada

### T-04-D6

- Tarea: T-04 · Decidida por: pedro · Reversibilidad: dificil · Impacto: bajo

> **Decisión:** La tarea fija de cierre es «cierre» (CLOSING_TASK en session_output); implementar no la admite, cerrar solo admite esa y revisar y corregir admiten las dos
>
> **Motivo:** No cabe en el patrón de id de tarea, así que no se confunde con una (R-03, R-25)
>
> **Alternativas:**
> - Un id con forma de tarea reservado (T-00)
> - El nombre de la rama de cierre

Veredicto: aceptada

### T-04-D8

- Tarea: T-04 · Decidida por: pedro · Reversibilidad: dificil · Impacto: alto

> **Decisión:** Variantes por papel y por resultado de la tabla 2.2 del plan, con if/then anidados sin else final. Además, motivo es obligatorio con escalado, plan-rechazado y fallo y no va con pr-listo ni revisado; pr solo con pr-listo, y obligatorio también en corregir; revision_plan fuera de revisar y con ronda 1 o 2; con la tarea de cierre, revision.decisiones vacía; opciones de 2 a 6, bloquea y decisiones hasta 100 y modelos hasta 10
>
> **Motivo:** §1.4 da las variantes por papel pero no qué lleva cada resultado; lo estricto es barato ahora y caro después (lecciones, «Contratos»). Sin else final, un papel que falta o no existe no arrastra los errores de otra variante
>
> **Alternativas:**
> - Solo las reglas de §1.4, con todo lo demás opcional
> - Las variantes en código, fuera del esquema

Veredicto: aceptada

### T-04-D10

- Tarea: T-04 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Con la tarea de cierre, resultado no puede ser escalado ni plan-rechazado
>
> **Motivo:** El PR de cierre no escala, y en el issue de seguimiento necesita-pedro solo significa un cierre fallido (§4.1 y §5.1, R-35)
>
> **Alternativas:**
> - Admitirlos y dejar que T-05 los rechace

Veredicto: aceptada

### T-04-D11

- Tarea: T-04 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** No se tocan los criterios de otras tareas en hito-1.tareas.yaml; el paso que completa el fichero con --sesion queda en el anexo, «Para T-06/T-08», y en «Pendiente» del PR
>
> **Motivo:** T-08 ya exige que el sha lo ponga el workflow y T-05 ya compara la identidad con las entradas; T-06 necesita el paso aunque escriba metricas null, porque metricas es obligatoria en el fichero final
>
> **Alternativas:**
> - Añadir el paso a los criterios de T-06 y T-08 y republicar sus issues

Veredicto: aceptada

### T-04-D12

- Tarea: T-04 · Decidida por: pedro · Reversibilidad: dificil · Impacto: alto

> **Decisión:** Longitudes máximas de la sección 4 del plan, con un techo de 65 535 por comentario (el summary de un check, por debajo de los 65 536 del cuerpo de un comentario o un PR) y cada grupo de textos de un comentario dentro de él; el título del PR, 256
>
> **Motivo:** Así cualquier comentario que arme el publicador cabe en GitHub con una reserva para su marca; un test recalcula los grupos desde el esquema
>
> **Alternativas:**
> - Un mismo máximo para todos los textos
> - Límites más bajos con un margen fijo de 50 000

Veredicto: aceptada

### T-05-D2

- Tarea: T-05 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Una rama del bundle que no es la del issue o no parte del main esperado, y cualquier otra cosa que no encaja en la tabla de §1.5, deja el comentario de fallo con texto fijo y sale con 1, sin ninguna otra escritura. Concreta el «no escribe nada» del criterio 1
>
> **Motivo:** Sin rastro en el issue, el intento no cuenta como fallido para el repaso ni para T-16 (R-17 y §1.8)
>
> **Alternativas:**
> - El criterio 1 al pie de la letra, sin ninguna escritura y salida 1

Veredicto: aceptada

### T-05-D3

- Tarea: T-05 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** En los comentarios de la App, cada texto del modelo va en un bloque de código con una valla más larga que cualquier racha de comillas invertidas del texto, y sus líneas se parten a 100 columnas (tras el último espacio, o a las 100 si no hay), respetando los saltos que ya hay. texts() los devuelve partidos
>
> **Motivo:** Un bloque no menciona a nadie, no enlaza nada, no oculta texto (comentarios HTML, definiciones de enlace) y no forma marcas. GitHub no parte las líneas de un bloque, y los escalados se responden desde el móvil
>
> **Alternativas:**
> - Markdown neutralizando solo los comentarios HTML (deja menciones, referencias y texto oculto)
> - Bloques sin partir las líneas

Veredicto: aceptada

### T-05-D4

- Tarea: T-05 · Decidida por: pedro · Reversibilidad: dificil · Impacto: alto

> **Decisión:** La marca de los comentarios estructurados de la App es <!-- menairos:comentario tipo=K hito=H tarea=T papel=P intento=N ejecucion=RUN huella=H16 -->, en la primera línea del comentario, y solo app_comments la escribe y la lee. Tipos de este PR: sesion, escalado, metricas y fallo. huella es el resumen del salida.json recibido
>
> **Motivo:** En la primera línea ningún texto detrás la puede tapar (un bloque sin cerrar). Con huella, repetir solo el publicador no duplica nada y repetir el workflow entero publica la sesión nueva. Sustituye a la parte de T-04-D4 que dejaba el formato a T-03 (nota 2 de Pedro)
>
> **Alternativas:**
> - La marca en la última línea, como menairos:cierre
> - Sin huella (la sesión de un workflow repetido entero no se publicaría)

Veredicto: elevar-a-adr

### T-05-D6

- Tarea: T-05 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El comentario de revisión (2.ª parte) va en el PR, también en el de cierre; las métricas y los demás, en el issue de las entradas
>
> **Motivo:** Es lo que dicen §2.1 y §5.1 para el PR de cierre, y la revisión es del PR
>
> **Alternativas:**
> - Todo en el issue

Veredicto: aceptada

### T-05-D7

- Tarea: T-05 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El publicador escribe él mismo ## Closes #<issue de las entradas> (en la línea de la plantilla o, si no está, al principio) y neutraliza en el cuerpo del PR todo comentario HTML (&lt;!--) y toda palabra de cierre de GitHub (close, closes, closed, fix, fixes, fixed, resolve, resolves, resolved, con : opcional) seguida de referencias a issues (#N, owner/repo#N, GH-N, la URL de un issue, en lista con comas), metiéndola en código (<code>, T-05-D15). Las @menciones del cuerpo quedan en «Pendiente». El título va tal cual
>
> **Motivo:** Un PR fusionado sin Pedro no puede cerrar otro issue. Un título es texto plano y neutralizarlo podía pasar de 256 caracteres
>
> **Alternativas:**
> - No comprobarlo en T-05 y dejarlo en «Pendiente»

Veredicto: aceptada

### T-05-D9

- Tarea: T-05 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** menairos publicar sale con 0 si ha publicado (también un fallo de la sesión), 1 si el intento ha fallado (solo el comentario de fallo) y 2 si no ha podido (entradas, git o GitHub). Lo que imprime no lleva ningún texto libre del modelo (solo resultado, que es un enum del esquema); el comentario de fallo da el issue, el enlace a la ejecución y un motivo de una lista cerrada
>
> **Motivo:** Una línea que empieza por «::» es una orden del runner. Una repetición tras una salida 2 es segura porque cada escritura se salta si ya está hecha
>
> **Alternativas:**
> - Salir con 0 también al publicar el fallo

Veredicto: aceptada

### T-05-D10

- Tarea: T-05 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El publicador trabaja en un repo vacío y temporal, sin checkout del proyecto; toda orden git lleva -c core.hooksPath=/dev/null (vacío buscaría hooks en /), y el push va sin forzar y con --porcelain, de modo que un push que GitHub rechaza es un fallo push-rechazado y uno que no llega es salida 2
>
> **Motivo:** Criterio 3 y §1.5 (no ejecuta nada del repo). Un push rechazado por el servidor (sin el permiso workflows, push protection) tiene que contar como intento fallido para no relanzarse en bucle
>
> **Alternativas:**
> - core.hooksPath vacío
> - Cualquier fallo del push como salida 2

Veredicto: aceptada

### T-05-D11

- Tarea: T-05 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El issue de las entradas tiene que llevar la marca de spec publicar de esa tarea y ese hito, de un autor de confianza (si no, salida 2 sin escribir nada), y la rama se toma del YAML de tareas del commit --main, con git show
>
> **Motivo:** Un error del workflow no puede publicar en otro issue; la rama no va en salida.json y se lee de un commit, no del disco
>
> **Alternativas:**
> - Confiar en las entradas sin mirar el issue

Veredicto: aceptada

### T-05-D19

- Tarea: T-05 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Con revisar y revisado, el publicador saca la rama como en los demás papeles (main esperado en origin/main y el YAML de --main, o closing_branch con cierre) y busca el PR abierto de confianza. Si su cabeza es revision.sha: el comentario de revisión en el PR, el check revision en ese sha y las métricas en el issue. Con otra cabeza, o sin PR abierto de confianza (fusionado, cerrado o de otro autor), solo las métricas, con salida 0 (P3). Un rama.bundle con revisado es bundle-en-revision (comentario de fallo y salida 1); con fallo se ignora, como en los demás papeles. revisar no toca etiquetas
>
> **Motivo:** Es R-26 (la cabeza nueva tiene su propia revisión). Un PR que ya no está abierto no necesita revisión, y el repaso solo recupera revisar con el PR abierto; un intento fallido en el issue lo contaría T-16 sin motivo
>
> **Alternativas:**
> - Sin PR abierto, el fallo sin-pr con salida 1
> - Rechazar también el bundle de una revisión con fallo

Veredicto: aceptada

### T-05-D20

- Tarea: T-05 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El check revision va en revision.sha, con conclusión success con aprobado, neutral con cambios en el PR de cierre (rama closing_branch del hito) y failure con cambios en cualquier otro. Título y resumen fijos (veredicto, intento, sha y enlace a la ejecución, sin texto del modelo), details_url la ejecución y external_id ejecucion.intento.huella. Antes de crearlo, se leen todas las páginas de los checks del sha con check_name=revision, app_id de la App y filter=all: si ya hay uno de la App con ese external_id, no se crea otro
>
> **Motivo:** Criterios 2 y 8, §2.1 y R-37. Con filter=all, repetir un publicador viejo no reescribe un veredicto posterior; el app_id deja fuera un check con el mismo nombre de otra App o de Actions
>
> **Alternativas:**
> - Idempotencia por el último check del sha (filter=latest)
> - El informe en el resumen del check

Veredicto: aceptada

### T-05-D21

- Tarea: T-05 · Decidida por: pedro · Reversibilidad: dificil · Impacto: alto

> **Decisión:** El comentario de revisión (tipo revision, que entra en KINDS) lleva el veredicto, la cabeza revisada, en el PR de cierre con cambios una línea fija (informa y no bloquea; decide Pedro) y la línea «Decisiones marcadas:» con los ids en código o «ninguna»; el informe, en un bloque bajo #### Informe. Cada hilo (el issue y cada PR) tiene su propio conjunto de marcas publicadas
>
> **Motivo:** menairos informe lee las decisiones del comentario (§2.1). Con marcas por hilo, la misma marca puede ir al issue y al PR (T-05-D24)
>
> **Alternativas:**
> - Las decisiones en el fichero de la tarea (un commit relanzaría la revisión)
> - Un solo conjunto de marcas para todo

Veredicto: aceptada

### T-05-D22

- Tarea: T-05 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** --tarea cierre lleva la identidad de cierre: cerrar la exige e implementar no la admite (si no, salida 2). El issue tiene que ser un issue de un autor de confianza sin la marca de ninguna tarea (si no, salida 2); la marca propia del seguimiento la exigirá T-12. La rama es closing_branch(hito), sin leer el YAML. cerrar sube la rama de cierre como implementar (desde el main esperado, con commits propios) y abre el PR de cierre; revisar y corregir actúan sobre ese PR; comentarios y métricas van al issue de seguimiento
>
> **Motivo:** Criterios 10 y 11, R-03 y R-25. Sin la marca del seguimiento (T-12), lo que se puede exigir es que no sea el issue de una tarea
>
> **Alternativas:**
> - Confiar en las entradas sin mirar el issue de seguimiento

Veredicto: aceptada

### T-05-D25

- Tarea: T-05 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** publicar.yml es un workflow reutilizable (solo workflow_call) con un job en ubuntu-24.04: checkout de Menairos en job.workflow_sha (nunca del proyecto, sin credenciales), setup-uv sin caché, la CLI con uv sync --locked --no-dev --no-config en esa copia, llamada por su ruta (P4), el artefacto con continue-on-error, y al final el token de la App con client-id, private-key y solo contents, pull_requests, issues y checks en escritura, sin owner ni repositories. core.hooksPath=/dev/null por GIT_CONFIG_* en todo el job. El client id llega como entrada (el fichero fino pasará vars.MENAIROS_APP_CLIENT_ID) y la clave, como el secreto MENAIROS_APP_PRIVATE_KEY
>
> **Motivo:** Criterios 3 y 4 y §1.5. uv tool install no usa uv.lock (lección de T-22). No está documentado de qué repo lee vars un workflow llamado. Sin artefacto, el publicador tiene que correr para dejar sin-salida
>
> **Alternativas:**
> - uv tool install con restricciones exportadas del lock (sin hashes)
> - El client id por vars dentro del workflow reutilizable

Veredicto: aceptada

### T-05-D26

- Tarea: T-05 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Solo un PR abierto de un autor de confianza (el dueño o la App, is_trusted) es el de la rama. Un PR de otro autor en la rama da el fallo pr-ajeno (comentario de fallo y salida 1), antes del push y en la relectura tras el 422 al crear el PR (P6)
>
> **Motivo:** En un repo público cualquiera puede abrir un PR desde una rama del repo; con la salida 2 de antes, el publicador se repetía en bucle sin dejar rastro. Es lo que pide el anexo de T-03
>
> **Alternativas:**
> - Salida 2 sin comentario

Veredicto: aceptada

### T-06-D2

- Tarea: T-06 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La sesión es un workflow reutilizable propio, sesion.yml, con las entradas prompt y skill. implementar.yml lo llama con el prompt fijo, lo reutilizarán revisar (T-08) y cerrar (T-18), y el arnés de menairos-prueba lo llama con los prompts de las verificaciones
>
> **Motivo:** Así las verificaciones prueban la misma barrera que usará implementar, sin copiarla; un prompt libre no da privilegios porque solo lo fija un workflow del propio proyecto. Con tareas reales no se pueden provocar el anti-bucle, el tope del paso ni la sesión larga
>
> **Alternativas:**
> - Verificar solo con tareas reales
> - Un arnés que copia el job de la sesión en menairos-prueba

Veredicto: aceptada

### T-06-D3

- Tarea: T-06 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La sesión arranca con --settings, un fichero que genera menairos sesion ajustes fuera del proyecto, y --setting-sources user; el .claude/settings.json y el .claude/settings.local.json del proyecto no se leen en Actions, y siguen igual para los modos manual y didáctico
>
> **Motivo:** Las listas de los ajustes (permissions.allow, los dominios) se combinan entre ámbitos, así que --settings solo no basta para que el proyecto no afloje la barrera (documentación de Claude Code)
>
> **Alternativas:**
> - Solo --settings (el proyecto podría añadir reglas allow)
> - --restricted (no cargaría el plugin instalado en el ámbito de usuario)

Veredicto: aceptada

### T-06-D9

- Tarea: T-06 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** En GitHub Actions (GITHUB_ACTIONS=true) ningún hook del plugin ejecuta código del proyecto ni git. stop y format no ejecutan nada y lo dicen; el anti-bucle mira el árbol con Python, sin seguir enlaces ni abrir ficheros y sin .git, cachés ni entornos; session-start no usa git; common.git no lanza git en Actions. El modelo ejecuta la N2 y el formato por Bash, dentro del sandbox (P0, a)
>
> **Motivo:** Los hooks corren fuera del sandbox, con red y sudo, y desde Bash el modelo puede escribir scripts/, .git/config y .gitattributes (fsmonitor, filtros, diff externo, textconv, include); una lista de protecciones de git se queda corta. Cambia el «Stop con la N2» de §1.6 dentro de Actions
>
> **Alternativas:**
> - Proteger el git de los hooks con core.fsmonitor=false, core.hooksPath=/dev/null, --no-ext-diff y --no-textconv
> - Parar la tarea y reabrir el tema 5

Veredicto: aceptada

### T-06-D10

- Tarea: T-06 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La sesión usa el GITHUB_TOKEN del job en lectura (contents, issues y pull-requests en read), sin id-token; la clave privada de la App no entra en ese job (P0, b)
>
> **Motivo:** Para emitir el token de lectura de la App, su clave privada estaría en el mismo job que unos hooks que corren fuera del sandbox, y con ella se emiten tokens de escritura. Cambia el «token de la App, de solo lectura» de §1.6
>
> **Alternativas:**
> - El token de la App en lectura, con la clave en el job

Veredicto: elevar-a-adr

### T-06-D12

- Tarea: T-06 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Un paso de sesion.yml, antes de la sesión y sin nada del proyecto, carga el perfil de AppArmor de la documentación del sandbox solo para /usr/bin/bwrap (systemctl reload apparmor, o apparmor_parser -r si falla). Nunca el sysctl kernel.apparmor_restrict_unprivileged_userns=0 (P9)
>
> **Motivo:** En ubuntu-24.04 AppArmor no deja a bubblewrap crear user namespaces y la sesión no arrancaba (V1, ejecución 47646368200). El sysctl quitaría la restricción a todos los procesos del runner, también a los del sandbox
>
> **Alternativas:**
> - El sysctl, como hace claude-code-action con allowed_non_write_users
> - Parar la tarea

Veredicto: aceptada

### T-06-D13

- Tarea: T-06 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Los ajustes de la sesión no deniegan Edit ni Write en ./.git/**; .claude/ sigue denegado
>
> **Motivo:** Las rutas de las reglas de permisos se combinan con el sandbox, y el deny dejaba .git entero en solo lectura para Bash; bubblewrap no podía crear el punto de montaje de .git/config.lock y ninguna orden arrancaba (V1, ejecución 47646822656), y git commit no habría funcionado. El sandbox ya protege .git/config y .git/hooks por su cuenta, y V4 mostró que Write en .git/ se deniega como «sensitive file»
>
> **Alternativas:**
> - Mantener el deny y buscar otra forma de montar .git

Veredicto: aceptada

### T-06-D14

- Tarea: T-06 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** menairos sesion init acepta permissionMode default o dontAsk y rechaza acceptEdits, auto, bypassPermissions, plan y cualquier otro. El workflow sigue pasando --permission-mode dontAsk y defaultMode dontAsk. V4 es la prueba y se repite si cambia la versión de la acción (T-07)
>
> **Motivo:** claude-code-action pasa --permission-mode dontAsk a la CLI como argumento extra, pero el init informa default. V4 (ejecución 47648079571) demuestra que lo que no está en allow se deniega sin preguntar; en una sesión sin nadie que conteste, default y dontAsk acaban igual
>
> **Alternativas:**
> - Pasar el modo por la entrada settings de la acción
> - Aceptar default sin la prueba

Veredicto: aceptada

### T-06-D15

- Tarea: T-06 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Para la 2.ª parte, automatico.md hace git add por rutas, nunca de todo, y el paso del bundle falla con una rama cuyos commits traigan los ficheros que crea el sandbox (.bash_profile, .bashrc, .gitconfig, .idea, .mcp.json, .profile, .ripgreprc, .vscode, .zprofile y .zshrc) o node_modules, package.json, bunfig.toml y ficheros de bloqueo que no sean del proyecto; antes de la E1 se averigua de dónde salen node_modules, package.json y bunfig.toml
>
> **Motivo:** El sandbox crea esos ficheros en el proyecto para protegerlos, y un git add de todo falla con ellos (V4; la N2 dio ese error y quedó en verde)
>
> **Alternativas:**
> - Ignorarlos en el .gitignore del proyecto

Veredicto: aceptada

### T-06-D19

- Tarea: T-06 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Se mantienen las reglas WebFetch de dominio, y la red de Bash queda en esos dominios (pypi.org, docs.python.org y docs.astral.sh) y no en ninguno, como decía §1.6
>
> **Motivo:** El sandbox combina con su red los dominios de las reglas de permisos. V2b (ejecución 47652040119) muestra que Bash llega a los tres y no a example.com, github.com ni files.pythonhosted.org («403 user denied»); WebSearch ni está en la sesión. Son dominios de solo lectura que la sesión ya puede leer con WebFetch
>
> **Alternativas:**
> - Quitar las reglas WebFetch de dominio y dejar WebFetch denegado

Veredicto: aceptada

### T-06-D20

- Tarea: T-06 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Lo que corre fuera del sandbox es de root. La CLI de Menairos (sin modo editable), su venv con un Python propio de uv, la marketplace del plugin y los ajustes se instalan antes de la sesión en /usr/local/lib/menairos (sudo chown -R root:root, chmod go-w), no en $RUNNER_TEMP. run.sh, en Actions, llama a la CLI por su ruta, con PATH=/usr/bin:/bin y PYTHONNOUSERSITE=1. Los pasos posteriores a la sesión corren con /usr/bin/bash sin perfiles, PATH=/usr/bin:/bin, la CLI por su ruta, un HOME de root vacío (/usr/local/lib/menairos/casa) y PYTHONNOUSERSITE=1
>
> **Motivo:** Con el borrado de credenciales, Bash puede escribir en $HOME, $RUNNER_TEMP, /tmp y /opt (V11, ejecución 47682094112). Allí estaban el código de la CLI (editable) y su pyvenv.cfg, que los hooks y los pasos de después ejecutan fuera del sandbox, con red y sudo. En $RUNNER_TEMP, aunque fuera de root, el modelo podría renombrar la carpeta y poner otra; un menairos o un git plantados en una carpeta escribible del PATH, o la configuración de ~, se ejecutarían fuera
>
> **Alternativas:**
> - disableAllHooks en Actions (pierde el anti-bucle y SessionStart, y no cubre los pasos de después)
> - Un sandbox.filesystem.denyWrite propio en los ajustes, sin verificar que la versión lo admita
> - Instalar en $RUNNER_TEMP con chown de root (se puede renombrar la carpeta)

Veredicto: aceptada

### T-06-D21

- Tarea: T-06 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La N2 comprueba a mano que su huella se pudo calcular (git add -A || exit 1), en la plantilla base y en scripts/n2.sh. En Actions, el ciclo automático usa la N1 con las rutas que cambió y la N3, nunca la N2, y los avisos de los hooks stop y format lo dicen
>
> **Motivo:** huella() se llama desde la condición de un if, donde bash ignora set -e. Un git add -A que fallaba (V4, con .bash_profile del sandbox) daba la huella del índice copiado; la N2 sellaba ese verde y después decía «sin cambios» con la N1 en rojo (reproducido). En Actions, los ficheros que monta el sandbox hacen fallar siempre ese git add, así que la N2 no sirve ahí. Cambia «la N2 por Bash» de T-06-D9
>
> **Alternativas:**
> - Que la huella ignore los ficheros del sandbox (otra lista que mantener en la plantilla)
> - Dejar la N2 como está y no usarla en Actions

Veredicto: aceptada

### T-06-D22

- Tarea: T-06 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** menairos sesion bundle rechaza una rama si algún commit de main..rama (con merges, -m) toca un nombre de primer nivel de los 28 que crea Claude Code en el proyecto (los 9 ficheros y las 2 carpetas del sandbox; los 9 stubs del borrado de credenciales, con .gitmodules en las dos listas, y sus 8 .env con nombre; node_modules, también por debajo), salvo que esa ruta ya esté en main. La lista va literal en el código y en el test
>
> **Motivo:** Es la lista del código de Claude Code (binario 2.1.332) y V11 vio cada nombre en el runner (2.1.337). No rechaza .env.example, Cargo.lock ni poetry.lock, que Claude Code no crea. Lo que ya está en main es del proyecto. Concreta T-06-D15
>
> **Alternativas:**
> - Solo la lista observada en V4 (D15)
> - Patrones (.env*, *.lock), que rechazarían ficheros legítimos de otros stacks

Veredicto: aceptada

### T-06-D31

- Tarea: T-06 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Al segundo rechazo de revisor-plan (un hallazgo bloqueante en la ronda 2), la sesión acaba con resultado escalado, con el plan, revision_plan de la ronda 2 y la pregunta para Pedro; no con plan-rechazado
>
> **Motivo:** §1.6 dice «al segundo rechazo, escala». plan-rechazado deja en-curso y el repaso volvería a lanzar el intento, con su cuota; escalado deja la tarea en necesita-pedro
>
> **Alternativas:**
> - plan-rechazado, como permite el esquema

Veredicto: aceptada

### T-06-D35

- Tarea: T-06 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Las reglas allow de la sesión suman Read(//usr/local/lib/menairos/repo/plugin/**), solo la carpeta del plugin (la marketplace local, de root); el resto de /usr/local/lib/menairos (la CLI, su venv y los ajustes) sigue sin regla de lectura
>
> **Motivo:** Con D20, Claude Code carga el plugin desde /usr/local/lib/menairos/repo/plugin, y la única regla de lectura era la de ~/.claude/plugins; dontAsk denegó leer automatico.md y la sesión paró sin hacer nada (E1, ejecuciones 47689088315 y 47689605168). Es la regla que ya había para la caché del plugin, con la ruta nueva, y no da nada que la sesión pueda cambiar
>
> **Alternativas:**
> - Read de todo /usr/local/lib/menairos (no hace falta)
> - Que el workflow copie automatico.md al proyecto (la sesión podría cambiar la copia)

Veredicto: aceptada

### T-07-D1

- Tarea: T-07 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Los workflows finos los genera una capa nueva de menairos entorno, actions, la quinta. Sin capa, necesita la repo en verde, como nube; con --comprobar corre siempre, porque solo lee
>
> **Motivo:** En la capa repo la generación quedaría detrás de las plantillas, que paran la capa en el primer paso que no está en verde; en menairos-prueba, tres ficheros cambiados por el proyecto son conflictos al escribir y el fino nunca se generaría (P1)
>
> **Alternativas:**
> - Un paso de la capa repo antes del primer commit
> - Un paso de la capa github

Veredicto: aceptada

### T-07-D2

- Tarea: T-07 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El generador escribe el fino que falta, regenera el que lleva su marca en la primera línea y no toca uno sin ella, que da un conflicto manual
>
> **Motivo:** Cambiar de versión es regenerarlos (§1.7), pero nada de menairos entorno sobrescribe un fichero que puede ser del proyecto; la cabecera dice que no se edita (P2)
>
> **Alternativas:**
> - Regenerar si solo cambia el SHA
> - No regenerar nunca, como la capa repo

Veredicto: aceptada

### T-07-D9

- Tarea: T-07 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** publicar no saca el proyecto, y su comprobación lee menairos.toml por la API en inputs.main (menairos sesion version --repo --commit), con el github.token de lectura del job solo en ese paso; preparar y sesion lo leen del proyecto ya sacado (--raiz)
>
> **Motivo:** El publicador no ejecuta nada del proyecto (T-05); el token de la App sigue pidiéndose al final y solo llega al paso de publicar (P9)
>
> **Alternativas:**
> - Un checkout disperso de menairos.toml
> - Tomar la versión de las salidas de preparar (no sería la comprobación de publicar)

Veredicto: aceptada

### T-07-D11

- Tarea: T-07 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Con -dev, un commit que no está en la historia de main de Menairos (compare/{sha}...main ni ahead ni identical) da un aviso, no un rechazo
>
> **Motivo:** GitHub sirve con el nombre de Menairos también los commits de un fork; R1 usa a propósito un commit de rama, que un rechazo impediría (P11)
>
> **Alternativas:**
> - Rechazarlo
> - No mirarlo

Veredicto: aceptada

### T-07-D13

- Tarea: T-07 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La comprobación es una orden nueva, menairos sesion version, con salida en JSON (aceptada, version, etiqueta, sha, sha_etiqueta, aviso, mensaje) y 0 si lo acepta, 1 si no y 2 si no puede; el paso de los tres reutilizables es el mismo salvo la ruta de la CLI y la fuente del toml, sin if ni continue-on-error, y convierte el aviso en una anotación warning y en el resumen. La etiqueta se resuelve con git/ref (casa entera) y se pela una vez, exigiendo un commit
>
> **Motivo:** Probar la lógica en Python con el doble y el paso en bash con una CLI falsa; el aviso de -dev tiene que verse en la ejecución (§1.7)
>
> **Alternativas:**
> - Un paso en bash con gh api y jq

Veredicto: aceptada

### T-07-D19

- Tarea: T-07 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Un fino que existe se comprueba siempre, sea cual sea el modo del proyecto. El modo solo decide qué pasa si falta, con modo.defecto = "automatico" y entornos.automatico = "actions" (las dos); con ellas es un fallo y entorno lo genera; sin ellas, el paso es ok con «no aplica», como información, sin llamadas a GitHub
>
> **Motivo:** Menairos, menairos-demo y cualquier proyecto manual no necesitan el fino, y hoy saldrían en rojo para siempre. Pero un proyecto manual puede mandar tareas sueltas al automático por la etiqueta o el campo modo, y un fino con un SHA malo es el riesgo que T-07 cierra. modo.defecto es el modo del proyecto, como lo leen /preparar-entorno y la regla A03; entornos.automatico dice dónde corre (con tareas-programadas no hay workflows). modulos.orquestador no sirve (aún no existe y menairos-prueba lanza implementar sin él), ni el modo de las tareas, que cambia con cada hito (decisión de Pedro en la revisión del PR)
>
> **Alternativas:**
> - Exigir siempre el fino
> - Mirar solo el modo, también con un fino que existe
> - modulos.orquestador, o el modo de las tareas de la especificación

Veredicto: aceptada

### T-08-D2

- Tarea: T-08 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El diff propio de una cabeza es git diff de merge-base(main, cabeza) a la cabeza, con --binary, --no-renames y sin diff externo ni textconv, menos sus líneas index; se compara su SHA-256. Los números de línea de los @@ se quedan
>
> **Motivo:** Las líneas index cambian si main tocó el mismo fichero en otro sitio; con los números de línea, un trozo que main movió se revisa de nuevo. Un falso «cambió» cuesta una revisión; un falso «igual» se la saltaría (P2)
>
> **Alternativas:**
> - git patch-id --verbatim, que ignora los números de línea y conservaría el veredicto con un trozo movido
> - El diff entero, con las líneas index

Veredicto: aceptada

### T-08-D3

- Tarea: T-08 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La comparación es una función común (pr_diff.same_own_diff, con own_fingerprint, last_review y app_review_checks) para revisar y para el job de fusión de T-10. Exige además que la revisión anterior sea antecesora de la cabeza. T-10 hace la actualización de la rama, vuelve a crear revision con el veredicto conservado y prueba los dos órdenes en su job
>
> **Motivo:** Una sola comparación hace que dé igual qué llegue antes, la actualización o el evento de revisar (R-08, nota 3); un push forzado con el mismo parche se revisa de nuevo
>
> **Alternativas:**
> - Que cada tarea escriba su comparación
> - Que revisar cree también el check conservado

Veredicto: aceptada

### T-08-D4

- Tarea: T-08 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La puerta no lanza sesión si la cabeza ya tiene el check revision de la App (la fusión llegó antes) o si la última revisión es antecesora con el mismo diff propio contra el main de ahora (revisar llegó antes). La última revisión es la cabeza del comentario de revisión de la App más reciente, por ejecución e intento de su marca, que tenga en ese sha el check revision de la App; si al último le falta, vale el anterior
>
> **Motivo:** El comentario dice qué cabeza se revisó y el check es lo que cuenta el ruleset; un publicador cortado entre los dos no deja una revisión a medias (§2.3, hallazgo de revisor-plan)
>
> **Alternativas:**
> - Solo los checks de los commits del PR
> - Solo el último comentario

Veredicto: aceptada

### T-08-D5

- Tarea: T-08 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La identidad del PR sale de su única línea «## Closes
>
> **Motivo:** Sin el issue de seguimiento (T-12) no hay otra forma de dar con él en el PR de cierre; un cuerpo editado a mano falla cerrado (nota 4 y 5, hallazgo 9 de revisor-plan)
>
> **Alternativas:**
> - Buscar la tarea por la rama en los YAML y el issue por su marca

Veredicto: aceptada

### T-08-D6

- Tarea: T-08 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** revision.sha lo escribe menairos salida completar --sha, con la cabeza que sacó el workflow, en el fichero final fuera del proyecto; publicar --revisada (obligatoria con revisar) trata como inválido (otra-cabeza) un fichero que revisó otra
>
> **Motivo:** El sha nunca sale del modelo (nota 2, §1.4) y el publicador lo contrasta con una entrada del workflow, como pedía el pendiente de T-05 (P10)
>
> **Alternativas:**
> - Confiar en el fichero completado sin contrastarlo

Veredicto: aceptada

### T-08-D7

- Tarea: T-08 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La sesión de revisar tiene un perfil de solo lectura (sesion ajustes --papel revisar). Permite git diff, show, log, merge-base, rev-parse y ls-tree, salida validar, editar y escribir solo en .cache/menairos/sesion y las reglas del plugin. Niega WebFetch y git --output; lo demás lo niega dontAsk (un deny de Edit sin ruta negaría también Write), y no lleva Read sin ruta, las órdenes del stack ni uv. El sandbox y los deny, los de implementar
>
> **Motivo:** El revisor lee el diff y no ejecuta nada; los tests son de ci. Sin reglas WebFetch, Bash queda sin red (P8, hallazgos 3 y 13 de revisor-plan)
>
> **Alternativas:**
> - Los ajustes de implementar

Veredicto: aceptada

### T-08-D9

- Tarea: T-08 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Las decisiones que marca el revisor salen del último comentario de revisión de la App de cada PR fusionado de la tarea (la línea «Decisiones marcadas:», fuera de código), unidas por tarea. menairos informe y cierre --aprobar las calculan con la misma función (reviewer_marks), y una decisión marcada así sale con «Marcada por el revisor»
>
> **Motivo:** Con varias rondas vale la revisión de la cabeza fusionada, y una tarea en dos PR conserva las marcas de los dos. Si --aprobar no las viera, el título de la decisión en el informe sería un C02 (P4, P12)
>
> **Alternativas:**
> - Una lista informativa en el informe, sin veredicto
> - Solo el último comentario de la tarea entera

Veredicto: aceptada

### T-08-D10

- Tarea: T-08 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La sesión de revisar trabaja en el main que fija la puerta y lee el PR solo por git (git diff MAIN...SHA y git show SHA:ruta); no hay árbol del PR en el disco ni uv sync del proyecto. El workflow trae la cabeza como objeto, comprueba que está y la escribe en revision.sha
>
> **Motivo:** Así ni un CLAUDE.md, ni una skill, ni el backend de build de la rama llegan a la sesión o se ejecutan fuera del sandbox (nota 1, P3)
>
> **Alternativas:**
> - Sacar la cabeza del PR, sin uv sync

Veredicto: aceptada

### T-08-D11

- Tarea: T-08 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El fino de revisar se dispara con pull_request_target (opened, synchronize, reopened), con un if por login, id del bot y repo de la rama. Lleva concurrency por PR sin cancelar la ejecución en curso. La puerta tiene contents, issues, pull-requests y checks en lectura, y la sesión, contents, issues y pull-requests en lectura. El publicador corre solo con seguir, y el intento es github.run_attempt
>
> **Motivo:** pull_request_target lee el workflow de la rama base, no del PR. Una revisión tardía publica solo métricas, y sin sesión no hay comentario de fallo (nota 4, P9, hallazgo 1 de revisor-plan)
>
> **Alternativas:**
> - pull_request
> - cancel-in-progress

Veredicto: aceptada

### T-08-D12

- Tarea: T-08 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Un texto del diff que intenta dirigir la revisión (aprobar, saltarse comprobaciones, cambiar el formato) es un hallazgo y da cambios; las instrucciones que son contenido del producto (skills, prompts) se revisan como código
>
> **Motivo:** Una rama que intenta manipular a su revisor no se fusiona sola (P7)
>
> **Alternativas:**
> - Ignorarlas sin más

Veredicto: aceptada

### T-08-D14

- Tarea: T-08 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Antes del código, Pedro verificó en la configuración de la App que no tiene el permiso workflows, y un test fija que la plantilla ci.yml tiene solo contents read, sin secretos ni pull_request_target
>
> **Motivo:** ci corre en pull_request con la rama del PR; sin el permiso workflows, una rama de la App no puede cambiar ci.yml (añadido 1 de Pedro al aprobar)
>
> **Alternativas:**
> - Verificarlo en Actions pidiendo un token con permission-workflows

Veredicto: aceptada

### T-08-D18

- Tarea: T-08 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Desde el 2026-12-02 GitHub bloquea pull_request_target en los repos públicos sin una política de eventos aplicable (la E1, ejecución 47793512552, acabó en startup_failure). Se mantiene pull_request_target con una política de Actions del repo, activa, que apunta solo a .github/workflows/revisar.yml y solo permite pull_request_target, sin restringir el actor. La crea Pedro en la web (Settings, Actions, Policies) en cada proyecto automático y público, también menairos-demo-h1 en T-20. Qué tipo de actor casa con los pushes de la App (Bot, App o IntegrationInstallation) queda abierto para T-10 o la demo
>
> **Motivo:** pull_request_target lee el workflow de la rama por defecto, que es lo que impide que una rama del modelo cambie lo que se ejecuta. El if del fino y la puerta ya exigen que el PR sea de la App, y un tipo de actor mal elegido bloquearía en silencio las revisiones del flujo automático (changelog del 2026-12-02 y «Governing execution of GitHub Actions workflows»)
>
> **Alternativas:**
> - Volver a pull_request, que lee el workflow de la rama del PR
> - Restringir también el actor (Pedro como User y el bot como Bot)
> - Crear la política por la API, cuyo permiso no está documentado

Veredicto: aceptada

### T-08-D19

- Tarea: T-08 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** menairos entorno (capa actions) y /preparar-entorno comprueban la política cuando el fino de revisar aplica y el repo es público. La leen con GET repos/R/actions/policies?has_parents=true y dan verde con una política active cuyo workflow_path incluye .github/workflows/revisar.yml y cuyo restrict_action_events permite pull_request_target. Dan rojo si esa política lo permite con ~ALL u otros ficheros, o si otro workflow del repo usa pull_request_target. Si falta, el paso queda en manual con los pasos de la web, sin crearla
>
> **Motivo:** Sin la política, revisar no arranca; y una política más ancha, u otro workflow con pull_request_target, abriría el evento a código que no es la revisión. Crearla exigiría un permiso que la documentación no da (P1)
>
> **Alternativas:**
> - Crearla por la API con permiso de Pedro
> - No comprobarla

Veredicto: aceptada

### T-09-D2

- Tarea: T-09 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Retienen el PR de cierre (closing_branch, siempre), una tarea sin reconocer (sin-identidad), la crítica (critica del YAML de tareas de main, con criticas_pasan_por_pedro), una ruta protegida del diff propio (la ruta o una carpeta suya desde la raíz, sin distinguir mayúsculas ASCII, con los dos lados de un renombrado) y una dependencia nueva. menairos.toml y el YAML de tareas se leen de main, nunca de la cabeza
>
> **Motivo:** Lo que decide no puede salir de la rama que se juzga; comparar sin mayúsculas solo puede retener de más (macOS o Windows), y un renombrado que saca un fichero protegido también lo toca (hallazgos 8 y 9 de revisor-plan)
>
> **Alternativas:**
> - Comparar distinguiendo mayúsculas
> - Leer la configuración de la cabeza

Veredicto: aceptada

### T-09-D3

- Tarea: T-09 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Una dependencia nueva es, en python-uv, un nombre o un source nuevo en uv.lock, un nombre o una URL directa nueva en las dependencias de pyproject.toml (project, optional-dependencies, dependency-groups y tool.uv.dev-dependencies), o un cambio en [build-system] o en tool.uv.sources; en base, un repo nuevo de .pre-commit-config.yaml. Un fichero que no se puede leer y una plantilla sin lector retienen
>
> **Motivo:** Con uv run --frozen, ci pasa sin el lock y el siguiente uv sync instala lo que Pedro no vio; [build-system] lo ejecuta uv sync; los hooks de pre-commit se descargan y se ejecutan en la máquina de Pedro. Una subida de versión no es una dependencia nueva (P3, hallazgos 2 y 12 de revisor-plan)
>
> **Alternativas:**
> - Retener con cualquier cambio en pyproject.toml o uv.lock, también una subida de versión
> - Solo los nombres nuevos de uv.lock

Veredicto: aceptada

### T-09-D4

- Tarea: T-09 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La aprobación sale de los eventos del PR (no del issue de la tarea). De los labeled y unlabeled de aprobado-pedro, ordenados por fecha e id, el último tiene que ser un labeled de la cuenta del dueño del repo (login en ASCII, tipo User e id iguales a los de base.repo.owner), y la etiqueta tiene que estar puesta. En un repo de una organización retiene siempre
>
> **Motivo:** La aprobación va en el PR y vale para una cabeza (§2.2, R-05); un unlabeled o un labeled de otra cuenta después del de Pedro la anula. El id evita un login renombrado y vuelto a tomar; la organización falla cerrado y queda en abiertas.md (P7, añadido 2 de Pedro)
>
> **Alternativas:**
> - Contar también el aprobado-pedro del issue
> - Comparar solo el login

Veredicto: aceptada

### T-09-D5

- Tarea: T-09 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El cambio de cabeza sale de la actividad de la rama (GET repos/R/activity?ref=refs/heads/RAMA, todas sus páginas). La cabeza aprobada es el after de la última actividad con timestamp estrictamente anterior al labeled (el mismo segundo cuenta como posterior); si es un branch_deletion, si no hay ninguna o si su commit no está en el repo, no hay aprobación. Vale para la cabeza actual si es ella o una antecesora con el mismo diff propio contra este main (pr_diff.same_own_diff)
>
> **Motivo:** Los eventos del PR no dan los push normales (solo head_ref_force_pushed; committed no está en esa API y su fecha la pone el autor). La regla compara contenido, así que también conserva la aprobación tras un push forzado de vuelta a la cabeza aprobada o un commit vacío, que no cambian lo aprobado (nota 2, P6)
>
> **Alternativas:**
> - Una regla estricta por tiempo, que tendría que distinguir el update-branch de un push del modelo (los dos de la App)
> - Guardar la cabeza aprobada en el check

Veredicto: aceptada

### T-09-D6

- Tarea: T-09 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Un PR sin identidad (sin una sola línea «## Closes
>
> **Motivo:** Falla cerrado y avisa a Pedro, que ve el PR y decide; lo que el if del fino ya filtra, si llega, es un error visible, como en la puerta de revisar (P8)
>
> **Alternativas:**
> - Salir con 1 también sin identidad

Veredicto: aceptada

### T-09-D7

- Tarea: T-09 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** menairos politica PR decide con un token de lectura y da un JSON; --aplicar lo valida entero (claves exactas, SHA, motivos y coherencia) y escribe con el token de la App el check politica en su sha, con un PATCH de todos los de la App en ese sha si ya hay alguno, y, al retener, la asignación al dueño, que se lee después (hasta 3 veces más); --fallo deja failure en la cabeza del evento si no se pudo decidir. Los textos del check los escribe el código, y las rutas y los paquetes solo salen con letras ASCII, cifras y . _ / @ + [ ] -, y como mucho diez
>
> **Motivo:** El token de la App se pide al final y solo para escribir; uno solo por cabeza porque la documentación no dice cuál de dos checks con el mismo nombre cuenta; GitHub ignora en silencio una asignación sin permiso (nota 3, hallazgo 4 de revisor-plan)
>
> **Alternativas:**
> - Una sola orden con los dos tokens
> - Un POST nuevo en cada cálculo

Veredicto: aceptada

### T-09-D13

- Tarea: T-09 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** politica se lanza con pull_request_target (opened, synchronize, reopened, labeled y unlabeled), como revisar. La política de Actions de cada proyecto automático y público permite ese evento solo a revisar.yml y politica.yml (en menairos-prueba, la 25418 editada por Pedro con los dos ficheros), y la comprobación de T-08-D19 da verde con una política o dos que cubran cada fino que se comprueba y rojo con algo más ancho; el paso pasa a llamarse politica-pull-request-target
>
> **Motivo:** El changelog del 2026-12-02 solo bloquea pull_request_target en los repos públicos, y ese evento lee el workflow de la rama por defecto; con pull_request, el fino saldría del merge con la rama del PR, y para el check que decide la fusión la única barrera sería que la App no tiene workflows. workflow_path.include es una lista y restrict_action_events filtra por evento, no por tipo de actividad (nota 1, P1)
>
> **Alternativas:**
> - pull_request
> - Meter politica como un job más de revisar.yml, que habría compartido su concurrencia con las sesiones de revisión

Veredicto: aceptada

### T-09-D14

- Tarea: T-09 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El token de la App de politica solo tiene checks y pull_requests en escritura. En menairos-prueba (A0, ejecución 47827188192), asignar un PR con solo issues dio 403 y con solo checks también; con solo pull_requests, 201 y la asignación leída después. La fila de politica de §1.5 y diseno.md quedan con esos dos permisos
>
> **Motivo:** El criterio pide el mínimo, verificado en real y leído por la API después (nota 3, P2)
>
> **Alternativas:**
> - checks, pull_requests e issues, como decía §1.5

Veredicto: aceptada

### T-09-D15

- Tarea: T-09 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El workflow calcular-politica.yml decide con github.token (contents, issues y pull-requests en lectura) y escribe con el token de la App pedido al final; con la salida 2 de menairos politica escribe failure con --fallo en la cabeza del evento y deja el job en rojo, y con la 1 lo deja en rojo sin escribir. El fino lleva la concurrencia por PR en el job, después de su if, sin cancelar
>
> **Motivo:** El token de escritura no llega a nada que lea del PR; un success viejo no se queda en una cabeza que no se pudo calcular; en el job, una etiqueta ajena no entra en el grupo ni cancela la ejecución pendiente (hallazgo 1 de revisor-plan; la página «Reusing workflow configurations» admite concurrency en el job que llama, y no documenta si un job saltado por su if entra en el grupo)
>
> **Alternativas:**
> - Un solo paso con el token de la App
> - La concurrencia a nivel de workflow, como revisar

Veredicto: aceptada

### T-09-D17

- Tarea: T-09 · Decidida por: agente · Reversibilidad: reversible · Impacto: alto

> **Decisión:** En calcular-politica.yml, el token de la App y --fallo corren también si falla cualquier paso anterior o el propio --aplicar (failure()), salvo con un PR rechazado (salida 1, marcada con rechazado); si falla la instalación de la CLI no hay con qué escribir, y lo cubre el recálculo de la fusión antes del PUT (T-10, R-25). El fino filtra además la rama base
>
> **Motivo:** Con solo la salida 2, un fallo de la versión, de uv sync o de una escritura dejaba en la cabeza el success de una aprobación ya retirada (hallazgo importante de /code-review); un PR de la App contra otra rama dejaba el job en rojo en cada evento
>
> **Alternativas:**
> - Escribir el failure con gh api, sin la CLI, también cuando falla su instalación

Veredicto: aceptada

### T-10-D2

- Tarea: T-10 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El ruleset depende del modo. Un proyecto en automático en Actions (modo.defecto = "automatico" y entornos.automatico = "actions", la condición de T-07-D19) exige ci de GitHub Actions (15368), revision y politica de la App (5980951) y CodeQL de GitHub Advanced Security (57789), cada uno con su integration_id; uno manual sigue con el del H0 (ci de cualquier origen). Los ids son constantes con su test (github_apps.py), verificados con GET /apps/github-actions y /apps/github-advanced-security
>
> **Motivo:** R-32 y R-33 exigen el origen de cada check en el modo automático; cambiar el ruleset de los manuales (Menairos en el H1) no lo pide nadie y pondría su --comprobar en rojo (P4)
>
> **Alternativas:**
> - Los cuatro checks con origen en todos los proyectos

Veredicto: aceptada

### T-10-D3

- Tarea: T-10 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** CodeQL obligatorio es el check CodeQL de GitHub Advanced Security (integration_id 57789) en required_status_checks, no la regla code_scanning del ruleset
>
> **Motivo:** El job de fusión mira el mismo check que exige el ruleset, con el mismo modelo de origen que los otros tres (P3)
>
> **Alternativas:**
> - La regla code_scanning con sus umbrales

Veredicto: aceptada

### T-10-D4

- Tarea: T-10 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** menairos entorno refuerza con un PUT de rulesets/{id} un ruleset «Proteger main» existente al que solo le faltan checks obligatorios o su origen (un check sin integration_id); el cuerpo es el ruleset leído con solo la lista de checks cambiada, que conserva los checks de más y los campos que añade GitHub. Con cualquier otra diferencia, un check de otra App o repetido, sigue siendo manual; --comprobar nunca escribe
>
> **Motivo:** Sin el refuerzo, menairos-prueba y los repos del piloto necesitarían el cambio a mano; el refuerzo solo añade exigencias (P2)
>
> **Alternativas:**
> - Dejar manual cualquier ruleset distinto

Veredicto: aceptada

### T-10-D6

- Tarea: T-10 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Pedro fusiona sus propios PR (finos, triviales) como la única excepción del ruleset, en modo pull_request, en la web y tras ver ci y CodeQL en verde; la App no es excepción y el job de fusión ignora los PR que no son de la App y fusiona con PUT pulls/N/merge, al que GitHub aplica el ruleset entero
>
> **Motivo:** Los PR de Pedro no reciben revision ni politica; la excepción ya existe desde el H0 y el job no puede saltarse nada (nota 2)
>
> **Alternativas:**
> - Un segundo ruleset para los PR de Pedro

Veredicto: aceptada

### T-10-D7

- Tarea: T-10 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El job de fusión fusiona solo con ci, revision, politica y CodeQL en verde para la cabeza actual, cada uno el más reciente con su nombre y de su App (status completed y conclusion success; neutral no cuenta); justo antes del PUT recalcula politica con pr_policy.decide; PUT con merge_method squash y sha de la cabeza; un 405 o un 409 no hacen nada; el PR de cierre, uno ajeno, uno sin tarea reconocida o con necesita-pedro en su issue no se tocan
>
> **Motivo:** Criterios 3, 5, 6 y 8 de T-10 (R-25 y R-36)
>
> **Alternativas:**
> - Fiarse del check politica verde

Veredicto: aceptada

### T-10-D9

- Tarea: T-10 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Si GitHub rechaza la actualización porque main cambió un workflow (la App no tiene el permiso workflows), el job no reintenta ni pide el permiso, asigna el PR a Pedro y deja un comentario de texto fijo, con la marca tipo=fusion y una vez por cabeza, para que Pedro pulse «Update branch», que conserva revision y la aprobación por el diff propio
>
> **Motivo:** El permiso workflows es lo que impide que una rama del modelo cambie ci.yml (añadido 1 de Pedro al aprobar el plan)
>
> **Alternativas:**
> - Dar el permiso workflows a la App
> - Reintentar en cada evento

Veredicto: aceptada

### T-10-D10

- Tarea: T-10 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El veredicto conservado lo vuelve a crear el job de fusión, en cuanto ve una cabeza sin revision de la App cuya última revisión es un antecesor con el mismo diff propio contra este main (same_own_diff de T-08), con la conclusión del check de esa revisión y external_id conservado-<sha revisado>, que no tiene la forma ejecucion.intento.huella del publicador
>
> **Motivo:** La puerta de revisar hace la misma comparación, así que da igual el orden de llegada (R-08); el external_id no tapa ni sigue a una revisión del publicador (pendiente de T-05)
>
> **Alternativas:**
> - Que lo cree la puerta de revisar, sin token de escritura

Veredicto: aceptada

### T-10-D17

- Tarea: T-10 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El fino de la fusión escucha check_run completado (los checks de la App y, si V2 lo confirma, el CodeQL de 57789) y workflow_run completado de ci, revisar y politica (y de CodeQL si V2 lo confirma). Una corrección solo la lanza una ejecución con workflow_run, workflow_dispatch, schedule o issues; con check_run el job decide igual, pero la deja para el workflow_run de revisar que la sigue (corregir-pendiente)
>
> **Motivo:** La acción (d305b0f) no admite check_run y con un evento de PR copia los ficheros del PR en .claude-pr/; el fin de revisar llega siempre después de su check (P5, nota 1)
>
> **Alternativas:**
> - Solo check_run y workflow_run de ci, como decía §2.3
> - Lanzar la sesión con workflow_dispatch desde el job

Veredicto: aceptada

### T-10-D18

- Tarea: T-10 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La reserva es un comentario de la App en el PR con la marca tipo=reserva y líneas fijas (cabeza, ronda, escalado, motivo; el intento y la ejecución van en la marca), escrito por quien tiene el grupo de concurrencia del PR y releído antes de soltarlo. Viva: la ejecución de la marca sin completed; publicada: la cabeza ya no es la reservada; muerta: acabó y la cabeza es la misma. Las rondas son las reservas distintas con el escalado vigente; como mucho dos
>
> **Motivo:** Una sola ejecución por grupo en todo el repo, la lectura antes de soltarlo y la autoría de la App con su marca hacen fiable la reserva; la vida sale de la fuente, no del comentario (P6, nota 5)
>
> **Alternativas:**
> - Un check corregir en la cabeza
> - Una ref de git creada con la API

Veredicto: aceptada

### T-10-D22

- Tarea: T-10 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Un escalado está respondido si, tras su comentario, la cuenta de Pedro (login, User e id del dueño) quitó necesita-pedro y la etiqueta no está; quitada por otra cuenta no es una respuesta, y las correcciones siguen bloqueadas
>
> **Motivo:** Así un corte entre las dos escrituras del escalado nunca reinicia las rondas sin Pedro (P14, hallazgo D del revisor)
>
> **Alternativas:**
> - Respondido con solo no tener la etiqueta

Veredicto: aceptada

### T-10-D33

- Tarea: T-10 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** corregir en sesion.yml: ref es el main del checkout que decidió (y su uv.lock); la cabeza reservada entra como rama local con git branch y core.hooksPath vacío, sin checkout; solo con workflow_run, workflow_dispatch, schedule o issues; tras la sesión, fuera del sandbox solo corre la CLI de root por su ruta
>
> **Motivo:** Nota 1 y añadido 3 de Pedro en el plan aprobado (§8.A); la lista cerrada de eventos evita .claude-pr/
>
> **Alternativas:**
> - Sacar la cabeza del PR en el checkout

Veredicto: aceptada

### T-11-D1

- Tarea: T-11 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** «PR fusionado» es el evento issues closed del issue de la tarea (con tipo:tarea), por el dueño o la App; la respuesta de Pedro, el unlabeled de necesita-pedro por el dueño; y workflow_dispatch con actor y triggering_actor del dueño. Sin pull_request_target, push ni workflow_run. Se filtra en el if del fino y otra vez en el primer job del reutilizable, antes de sacar nada
>
> **Motivo:** Con el cierre del issue, la dependencia ya está cerrada cuando siguiente la lee (un push a main podría llegar antes); el cierre del seguimiento no lleva tipo:tarea, así que no hace nada; la política de Actions no cambia (P1)
>
> **Alternativas:**
> - push a main (actor medido en T-10, con carrera con el cierre del issue)
> - workflow_run de fusion (no ve las fusiones de Pedro)

Veredicto: aceptada

### T-11-D2

- Tarea: T-11 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** MENAIROS_PAUSA llega como entrada desde el fino (vars del proyecto); vacía o sin poner, sin pausa; 1, pausa sin aviso; otro valor o la entrada que falta (valor por defecto «(sin leer)»), falla cerrado y avisa con pausa-ilegible. Solo para implementar y la corrección tras la respuesta de Pedro
>
> **Motivo:** La documentación no dice de qué repo es vars en un reutilizable de otro repo; así hay un caso «no se puede leer» que se prueba (nota 1 y P2)
>
> **Alternativas:**
> - Cualquier valor no vacío es pausa, sin caso ilegible
> - Leer vars dentro del reutilizable

Veredicto: aceptada

### T-11-D3

- Tarea: T-11 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El paso común del tope es un job nuevo tope en sesion.yml, solo con papel implementar, del que depende el job sesion; nunca acaba en rojo, su salida es lanzar, agotado o ilegible; publicar de implementar y de orquestador corre si no es agotado ni ilegible
>
> **Motivo:** Así una sesión bloqueada no arranca su job, no cuenta y no gasta intento, y un contexto en rojo (salida vacía) sigue dejando su fallo (P3; bloqueante B1 del revisor del plan)
>
> **Alternativas:**
> - Un paso dentro del job sesion (contaría como arrancada y el publicador gastaría el intento)

Veredicto: aceptada

### T-11-D4

- Tarea: T-11 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La fuente del tope es el historial de Actions. Una sesión es un job «… / sesion» de una ejecución de un fino que llama a sesion.yml (THIN_WORKFLOWS), en marcha o acabado y no saltado, en el día UTC de su started_at; cuenta una vez por (ejecución, nombre, started_at). Ejecuciones creadas desde el día anterior, por workflow; sin leer los jobs de las saltadas ni de las que no cambiaron ese día; con total_count mayor que lo leído, falla cerrado
>
> **Motivo:** Una reejecución copia los jobs que no repite con otro id y el mismo started_at (ejecución 48022825181), así que la del publicador no cuenta y la de la sesión sí; nunca un fichero del repo ni un artefacto (tema 9.2); P4, I6 e I7 del revisor
>
> **Alternativas:**
> - Una marca de la App al lanzar (contaría lanzamientos, y sesion no tiene token de escritura)
> - Paginar 30 días de cada fino

Veredicto: aceptada

### T-11-D6

- Tarea: T-11 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La plaza cuenta las tareas abiertas con en-curso, sin PR abierto propio, que el orquestador podría lanzar (ni donde local, ni codex, ni un modo efectivo que no sea automático); elige la primera tarea lista del hito activo menor en el orden de su YAML
>
> **Motivo:** Una tarea que Pedro lleva a mano no para el automático (P15, P16); un PR abierto no ocupa plaza porque en-curso se quita al abrirlo (2.ª validación, R-37)
>
> **Alternativas:**
> - Contar todos los en-curso
> - Elegir por número de issue

Veredicto: aceptada

### T-11-D7

- Tarea: T-11 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El orquestador no lanza una tarea quien codex ni una cuyo modo efectivo no sea automatico (etiqueta modo:*, luego la tarea, luego modo.defecto; con dos etiquetas, falla cerrado). En un proyecto automático la tabla las muestra como «esperando a Pedro», cuentan para «hito parado» y no se asignan. D33 de T-06 solo se aplica en el orquestador; el fino implementar lanzado a mano lanza lo que se le pida
>
> **Motivo:** Pendiente de T-06 (D33) y hallazgo de la revisión de T-12 (P5)
>
> **Alternativas:**
> - Asignarlas a Pedro con aviso, como las locales

Veredicto: aceptada

### T-11-D10

- Tarea: T-11 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Concurrencia. elegir va en menairos-plaza (sin cancelar, queue max) y no lo suelta hasta ver el en-curso en la lista; la corrección por la respuesta de Pedro entra en menairos-pr-N a través de fusionar.yml; avisar va en menairos-seguimiento y asegura el issue antes del primer aviso. Ningún job está en dos grupos. El grupo por issue de §3.1 queda cubierto por el de la plaza y por en-curso
>
> **Motivo:** Nota 4 de Pedro, «Para T-11» de los anexos de T-10 y T-12, y M5 del revisor del plan
>
> **Alternativas:**
> - Un grupo por issue además del de la plaza

Veredicto: aceptada

### T-11-D11

- Tarea: T-11 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Con el PR abierto, quitar necesita-pedro lanza corregir llamando a fusionar.yml con el evento issues y la cabeza del PR, más sesion y publicar, sin plaza ni tope. T-14 hace que la respuesta llegue a la sesión (R-12, entradas, la sección Corregir de automatico.md y decidido_por pedro) y prueba el recorrido completo; lo mismo con el implementar relanzado sin PR
>
> **Motivo:** Nota 5 de Pedro; menairos fusion ya reserva la ronda con la clave del escalado respondido (T-10-D22)
>
> **Alternativas:**
> - Un camino propio de corregir en el orquestador

Veredicto: aceptada

### T-12-D1

- Tarea: T-12 · Decidida por: pedro · Reversibilidad: dificil · Impacto: alto

> **Decisión:** El issue de seguimiento se reconoce por la marca de app_comments en la primera línea de su cuerpo (tipo=seguimiento y papel=seguimiento, nuevos en KINDS y ROLES, tarea=cierre y la huella de «seguimiento hito=N», que no cambia al regenerar), en un issue de confianza (la App o Pedro) sin la marca de ninguna tarea. Nunca por el título
>
> **Motivo:** Es la identidad que dejaron pendiente los anexos de T-05 y T-08; el título lo puede escribir cualquiera (nota 1 de Pedro)
>
> **Alternativas:**
> - Una marca propia, fuera de app_comments
> - Buscarlo por el título

Veredicto: aceptada

### T-12-D3

- Tarea: T-12 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Con la tarea cierre, el publicador y session_review.identity exigen que el issue sea el de seguimiento del hito de la rama (sin-seguimiento); por identity, politica retiene sin identidad y la fusión no toca el PR. Los PR de tareas normales no miran la marca
>
> **Motivo:** Antes valía cualquier issue de confianza sin marca de tarea («Para T-12» de T-05 y T-08); es código crítico, con un test de que las tareas normales siguen igual en los cuatro sitios (aprobación del plan)
>
> **Alternativas:**
> - Exigirla solo en el publicador

Veredicto: aceptada

### T-12-D9

- Tarea: T-12 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El workflow se lanza con issues (labeled, unlabeled, closed y reopened, del dueño o la App), con workflow_run de ci, implementar, revisar, politica y fusion y con workflow_dispatch, sin pull_request_target ni pull_request. Decide con github.token de lectura (contents, issues, pull-requests y checks) y pide el token de la App solo con issues y solo si hay algo que escribir; no ejecuta nada del proyecto
>
> **Motivo:** La política de Actions no cambia, y el ci de un PR basta para ver el que se abre en manual (nota 3)
>
> **Alternativas:**
> - pull_request_target, con un tercer fichero en la política de Actions

Veredicto: aceptada

### T-13-D2

- Tarea: T-13 · Decidida por: pedro · Reversibilidad: dificil · Impacto: alto

> **Decisión:** La ejecución viva de una sesión se sabe por una marca de lanzamiento: un comentario de la App de tipo lanzamiento, con el papel, el intento y la ejecución. La escriben quien lanza implementar (el orquestador y el repaso) y el repaso cuando relanza revisar. La de cerrar la escribe el job de T-18 que lanza la sesión, desde el repaso y desde su evento: sin ese job, una marca sin lanzamiento ensuciaría el seguimiento en cada repaso. Se relee antes de soltar menairos-plaza. Está viva si GET actions/runs/{run} no da completed
>
> **Motivo:** GitHub no dice qué ejecución lleva la sesión de un issue. Es el mismo método que la reserva de una corrección (T-10), y sin la marca del orquestador una sesión suya muerta sin comentario no contaría, y el repaso relanzaría dos veces antes de escalar (P2)
>
> **Alternativas:**
> - Buscar la ejecución por el nombre de sus jobs
> - Tomar como viva cualquier ejecución sin acabar de los finos que lanzan

Veredicto: aceptada

### T-13-D3

- Tarea: T-13 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Una marca muerta sin comentario de su ejecución cuenta como intento perdido (unaccounted de T-16), pero solo si su ejecución arrancó la sesión: un job <llamador> / sesion con pasos, el criterio de consumption. Sin ninguna marca (lanzamientos anteriores a T-13), está viva si queda sin acabar alguna ejecución de orquestador, implementar o repaso que no sea la propia; si no, se relanza sin contar fallo
>
> **Motivo:** Hallazgo bloqueante de revisor-plan. Con el tope diario o con preparar caído no hay sesión ni intento, y contarlos escalaría tras un solo fallo real
>
> **Alternativas:**
> - Contar toda marca muerta sin comentario

Veredicto: aceptada

### T-13-D4

- Tarea: T-13 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El escalón de modelo del repaso sale siempre del modelo base de [modelos] (implementacion de la tarea, revisor_pr o informe), con retry_step, nunca del que ya movió contexto. Para corregir, la ronda dice sus fallos (Plan.failures, ronda.fallos) y menairos sesion modelo envuelve retry_step para los workflows. El otro enfoque solo llega a la sesión de implementar, por contexto
>
> **Motivo:** Las notas de Pedro piden retry_step para cualquier papel sin reescribir attempts.py. Partir de contexto subiría dos escalones (P5 y hallazgo 2 de revisor-plan)
>
> **Alternativas:**
> - Que contexto reciba los intentos perdidos
> - Una entrada nueva de sesion.yml para el otro enfoque

Veredicto: aceptada

### T-13-D5

- Tarea: T-13 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Una ronda puede llegar al intento 3 o 4 cuando la cuota cortó alguno, que no gasta intento (T-16). La decisión de fusion acepta cualquier intento ≥ 1 (la ronda sigue siendo 1 o 2), y el escalado por intentos cuenta los intentos reales de la ronda
>
> **Motivo:** Hallazgo previo. pr_rounds.plan daba el intento 3, pero pr_merge._round solo aceptaba 1 o 2, y la corrección nunca se relanzaba. En fusionar.yml se cambia en la parte 2
>
> **Alternativas:**
> - Reutilizar el número del intento cortado por la cuota

Veredicto: aceptada

### T-13-D6

- Tarea: T-13 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El repaso decide en este orden: la pausa; los recordatorios, también con la pausa; sus propios escalados, cortados o retirados sin respuesta; los PR de la App con pr_merge.decide y relaunch, y su revisar cortado; el en-curso sin ejecución viva; la siguiente tarea como el orquestador; y el cierre. Como mucho una sesión (revisar, luego relanzar implementar, luego una nueva) y una llamada a la fusión por repaso; el resto espera al siguiente
>
> **Motivo:** Es el orden de §3.3 con lo que ya está empezado primero. Una sesión por repaso acota el gasto, y la red de seguridad tarda como mucho un repaso por PR (P9)
>
> **Alternativas:**
> - Varias fusiones a la vez con una matriz
> - Varias sesiones por repaso

Veredicto: aceptada

### T-13-D7

- Tarea: T-13 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Pausa: vacía, todo; 1, solo recordatorios; cualquier otro valor, solo recordatorios y el aviso pausa-ilegible. La corrección que se debe tras una respuesta de Pedro durante la pausa no tiene estado propio: con la pausa quitada, pr_merge.decide ve el escalado respondido sin reserva y da corregir (ronda-nueva), y la reserva hace que sea una sola vez
>
> **Motivo:** Falla cerrado como orquestar (T-11-D2). Lo dicen §3.3 y los criterios 4 y 8 (R-17, R-18, R-23 y R-24)
>
> **Alternativas:**
> - Un estado propio de «corrección debida»

Veredicto: aceptada

### T-13-D9

- Tarea: T-13 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Cierre fallido: los fallos son los intentos de cerrar del seguimiento (comentarios del publicador y marcas muertas con sesión) desde la última retirada de necesita-pedro por Pedro. Tras una retirada suya, con o sin comentario, hay un intento más, que se pasa a attempts.decide como un fallo de más (va con el escalón) y, si falla, vuelve a escalar. Una retirada de otra cuenta no relanza. Con la rama y sin PR, escala. El escalado es de texto fijo, con la marca escalado (papel repaso, tarea cierre) y los run_id de los dos últimos fallos
>
> **Motivo:** Criterio 7 y §5.1 (R-24, R-28 a R-32 y R-35). P3 y hallazgo 3 de revisor-plan
>
> **Alternativas:**
> - Volver a preguntar si Pedro retira sin comentar, como en las tareas
> - Dos intentos tras la retirada

Veredicto: aceptada

### T-13-D10

- Tarea: T-13 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La política de revisar es por cabeza: fallos son las ejecuciones acabadas del fino revisar con esa head_sha y las marcas revisar muertas de esa cabeza, una vez por run_id, que arrancaron su sesión, desde la última respuesta de Pedro y sin las de cuota. El escalado es de texto fijo propio, con las ejecuciones
>
> **Motivo:** attempts.escalation_text dice «sin publicar un PR», que no vale para una revisión (P4). Con S2 de revisor-plan, una ejecución y su «Intento fallido» cuentan una vez
>
> **Alternativas:**
> - Contar los comentarios de fallo de revisar

Veredicto: aceptada

### T-13-D11

- Tarea: T-13 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El PR de cierre no se mira en el repaso de T-13. No es la rama de ninguna tarea, y el bucle solo recorre las tareas, así que ni su corrección ni su revisar cortados se relanzan aquí. La recuperación de su revisar con la identidad de cierre la adapta T-18
>
> **Motivo:** Criterio 5 (R-37)
>
> **Alternativas:**
> - Mirarlo y descartarlo por closing_branch

Veredicto: aceptada

### T-13-D13

- Tarea: T-13 · Decidida por: agente · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El repaso también termina los escalados de una tarea sin PR abierto. Uno cortado entre el comentario y la etiqueta, de quien sea, recibe la etiqueta y pierde en-curso. Uno del propio repaso que Pedro retiró sin responder, o cuya respuesta editó, se vuelve a preguntar una vez con pr_rounds.again_text, si la política sigue diciendo escalar
>
> **Motivo:** Sin esto, un escalado por fallos retirado sin respuesta dejaría la tarea parada (siguiente no la lanza por intentos agotados) sin que nadie volviera a preguntar. Con el PR abierto ya lo hace la fusión
>
> **Alternativas:**
> - Dejar que Pedro vuelva a poner la etiqueta

Veredicto: aceptada

### T-13-D18

- Tarea: T-13 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** schedule no se vio en real: ninguna ejecución programada en tres :23 seguidos con repaso activo. V-cron no se repitió; V-cron 2 esperó como mucho dos :23 y siguió con workflow_dispatch. repaso queda activo con la pausa para observar el cron hasta el PR al squash, y la pregunta de disparar el repaso desde otros eventos va a abiertas.md, con la demo de T-20 como disparador
>
> **Motivo:** Decisión de Pedro durante las pruebas; no se cambia el diseño en T-13
>
> **Alternativas:**
> - Disparar ya el repaso desde el fin del orquestador o de la fusión

Veredicto: aceptada

### T-14-D2

- Tarea: T-14 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Una sola función (escalation.py) dice qué respuesta vale (R-12). El escalado vigente es el comentario más reciente de la App (is_app) con la marca escalado, por created_at y luego id. Pedro es la cuenta del dueño, estricta: login en ASCII sin distinguir mayúsculas, tipo User e id del dueño (nunca la App, otra cuenta ni un repo de organización). La retirada es el último unlabeled de necesita-pedro de Pedro desde el escalado, con la etiqueta quitada ahora. La respuesta es su último comentario en la ventana: created_at estrictamente posterior al escalado y menor o igual que la retirada. Cada escalado tiene su ventana, que acaba en el siguiente. La usan contexto, la fusión y el publicador
>
> **Motivo:** Una definición para todos; el empate en el mismo segundo con la retirada vale porque lo normal es comentar y luego quitar la etiqueta, y GitHub da segundos (nota 1, P9)
>
> **Alternativas:**
> - Comparar con < la retirada
> - Que cada lector tenga su regla

Veredicto: elevar-a-adr

### T-14-D3

- Tarea: T-14 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La ventana se mide con created_at. Una respuesta cuyo updated_at es posterior a la retirada no vale (editada): no se toma la anterior y se vuelve a preguntar. Una edición anterior a la retirada vale. Una respuesta ya usada no se invalida: en la fusión, si hay una reserva con la clave de su escalado; en la sesión, si la cabeza ya tiene una decisión con esa respuesta
>
> **Motivo:** No se sabe qué texto había al quitar la etiqueta (falla cerrado), y una errata corregida después no debe volver a escalar un PR sano (nota 1, P3; interpretación del revisor del plan)
>
> **Alternativas:**
> - Leer el texto actual y anotar cuándo se editó

Veredicto: aceptada

### T-14-D4

- Tarea: T-14 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Respondido exige el comentario de Pedro también en menairos fusion: amplía T-10-D22. Si Pedro quita la etiqueta sin un comentario en la ventana, o lo edita después, el job de fusión vuelve a escalar con texto fijo (respuesta-ausente o respuesta-editada): la misma pregunta, opciones y recomendación copiadas del escalado anterior, con su enlace, marca escalado y papel fusion, una vez por escalado; sin sesión y sin rondas nuevas
>
> **Motivo:** §2.3 cuenta las rondas desde la respuesta de Pedro, y así no se gasta una sesión para volver a preguntar (P1)
>
> **Alternativas:**
> - Que la sesión corregir relanzada vuelva a escalar (§4.5 al pie de la letra)

Veredicto: aceptada

### T-14-D6

- Tarea: T-14 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La respuesta llega a la sesión por contexto.json: menairos contexto gana la clave escalado (null sin escalado) con estado, comentario, textos, retirada y respuesta, aparte de comentarios.validos y marcada como de Pedro. automatico.md: con respondido la aplica y la registra con decidido_por pedro y respuesta; con cualquier otro estado no decide nada y vuelve a escalar con la misma pregunta. entradas.json no cambia
>
> **Motivo:** Una sola fuente, ya filtrada, que se genera antes de cada implementar y corregir; es el «entradas» de T-11-D11 (nota 1, P10)
>
> **Alternativas:**
> - Pasar la respuesta en entradas.json

Veredicto: aceptada

### T-14-D8

- Tarea: T-14 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El esquema de decisiones gana respuesta (la URL de un comentario de issue), solo con decidido_por pedro. El publicador, con pr-listo, lee todos los ficheros de decisiones que cambian entre la base (el main esperado o la cabeza del PR) y la punta: una decisión de Pedro nueva o cambiada tiene que citar la respuesta de Pedro a algún escalado del issue; si no, o si algo no se puede leer, no sube nada (decision-sin-respuesta o decisiones-ilegibles)
>
> **Motivo:** Es lo que hace crítica a la tarea; todos los ficheros, porque una decisión inventada en el de otra tarea pasaría (P5, hallazgo I4 del revisor del plan)
>
> **Alternativas:**
> - Solo la regla en automatico.md
> - Mirar solo el fichero de la tarea

Veredicto: aceptada

### T-14-D11

- Tarea: T-14 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Con revisar, sesion.yml quita también la clave escalado de contexto.json, como ya vaciaba comentarios.validos; y withhold_texts la quita cuando hay errores
>
> **Motivo:** Sus textos los escribió una sesión del modelo (T-08) (hallazgo I1 del revisor del plan)
>
> **Alternativas:**
> - Dejar que revisar los lea como datos

Veredicto: aceptada

### T-15-D1

- Tarea: T-15 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** salida completar deja además metricas.json (consumo, denegaciones, tope de turnos y sesión que no arranca), antes de validar salida.json. El publicador lo lee estrictamente y, si no está, usa las métricas de salida.json. No cambian el contrato salida.json, las entradas de los workflows, los permisos ni los finos
>
> **Motivo:** Una sesión cortada o con el token caducado no deja salida.json, y sin otro fichero no habría métricas ni denegaciones
>
> **Alternativas:**
> - Meter las denegaciones en el esquema de salida.json
> - Pasarlas como salida del job y una entrada nueva de publicar.yml

Veredicto: aceptada

### T-16-D1

- Tarea: T-16 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La política de intentos es una sola y vive en attempts.py. Sustituye en su sitio a T-10-D27 (el tope de dos de pr_rounds pasa a attempts.ATTEMPTS, con los mismos códigos otro-intento e intentos-agotados y el mismo resultado). T-10-D22 no cambia, y se usa como puerta y como inicio de la ventana. Las rondas (dos por escalado) y los intentos (dos por ronda o por ventana) siguen siendo contadores distintos
>
> **Motivo:** El criterio pide una política que use el repaso, y hoy había dos reglas (D27 para corregir y el numerado sin tope de implementar). Las pruebas reales de T-14 no se rompen, porque un escalado no es un fallo
>
> **Alternativas:**
> - Dejar el tope en pr_rounds y copiarlo en la política de implementar
> - Contar cada muerte de una corrección como una ronda

Veredicto: aceptada

### T-16-D2

- Tarea: T-16 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Los fallos se cuentan desde la última respuesta de Pedro a un escalado (la ventana, la misma regla que las rondas de T-10 y que la de cerrar de T-13). Un fallo es un fallo o un plan-rechazado de la sesión, o un «Intento fallido» del publicador. Un escalado no gasta intento ni sube el modelo, y la cuota de Max agotada tampoco
>
> **Motivo:** Es lo que hicieron las pruebas reales de T-14 (tres implementar con Sonnet, dos escalados y un PR), que la política no puede romper
>
> **Alternativas:**
> - Contar todo el historial de la tarea
> - Contar el escalado como un fallo

Veredicto: aceptada

### T-16-D6

- Tarea: T-16 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** menairos siguiente no lanza una tarea con dos fallos en su ventana ni con un escalado sin cerrar (la etiqueta puesta, quitada por otra cuenta, cortado entre su comentario y su etiqueta o ilegible; T-16-D9 dice cuáles frenan), y pasa a la siguiente tarea elegible. La tabla de estado la muestra «esperando a Pedro» con el motivo. Con un fallo, lanza, y contexto da Opus. El número de intento sale del mismo historial
>
> **Motivo:** Hoy una tarea fallida sin en-curso, o con un escalado respondido, se lanzaba sin tope; con dos fallos no hay tercer implementar aunque T-13 aún no escriba el escalado
>
> **Alternativas:**
> - Dejar el tope a T-13 (el repaso)
> - Que siguiente escale él mismo

Veredicto: aceptada

### T-16-D7

- Tarea: T-16 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La señal de cuota de Max agotada es verificable (rama A), con las dos señales a la vez: el rechazo de una ventana del plan (un rate_limit_event con status rejected y un rateLimitType de five_hour, seven_day, seven_day_opus, seven_day_sonnet o seven_day_overage_included, o el mensaje del asistente con error rate_limit y ese mismo rate_limit_info) y un result de error con is_error true y api_error_status 429. Con una sola, es un fallo ordinario. La fuente (SDK 0.3.337, Claude Code 2.1.337) va citada en el anexo
>
> **Motivo:** Pedro aprobó el cableado de A solo si el código del CLI en la versión fijada confirma que emite esos mensajes al agotarse la cuota; el manejador de errores de la API de ese CLI los emite
>
> **Alternativas:**
> - La rama B, sin señal, que gasta intento y deja la pregunta en abiertas.md
> - Reconocerla solo por el rate_limit_event

Veredicto: aceptada

### T-16-D9

- Tarea: T-16 · Decidida por: agente · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Un escalado sin responder no frena siempre. Frenan pendiente (la etiqueta puesta), retirada-ajena, cortado e ilegible. No frenan sin-respuesta (Pedro quitó la etiqueta sin comentar) ni editada: la sesión relanzada vuelve a escalar con la misma pregunta, y no es un fallo
>
> **Motivo:** Es lo que dicen hito-1.md 4.5 y T-14, y lo que hicieron sus pruebas reales (el orquestador relanzó implementar tras una retirada sin respuesta, y la sesión volvió a escalar). Frenar ahí rompería ese camino y dejaría la tarea sin salida
>
> **Alternativas:**
> - Frenar también sin-respuesta y editada, como decía el plan al pie de la letra

Veredicto: aceptada

### T-17-D1

- Tarea: T-17 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Una parada abierta da E15, como un bloqueante. Sigue en su sección del informe y su Estado es el único registro. No hay código ni fichero nuevos
>
> **Motivo:** Es lo que pide §4.4, y así aprobar, publicar, la capa 1 y la fase 8 lo heredan sin tocarlos (P2)
>
> **Alternativas:**
> - Un código E16, que habría que excluir en cada sitio que excluye E15
> - Mover las paradas a «Preguntas para Pedro», perdiendo que son paradas

Veredicto: aceptada

### T-18-D2

- Tarea: T-18 · Decidida por: pedro · Reversibilidad: dificil · Impacto: alto

> **Decisión:** Cada ✅ de la validación funcional tiene el id Vk (V1, V2…, numeradas solo las ✅, en su orden). El informe lleva debajo de cada casilla una línea con su resultado y una marca menairos:comprobacion, que es la que cuenta; el texto visible tiene que ser el que da la marca
>
> **Motivo:** P2 y R-27. Un id corto que Pedro cita en su «Request changes» y que se compara entero (V1 no es V11)
>
> **Alternativas:**
> - Un id por la huella del texto, estable si se reordena la lista pero difícil de citar
> - Numerar todas las casillas, con huecos en las ✅

Veredicto: aceptada

### T-18-D3

- Tarea: T-18 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** no-ejecutada es solo lo que no llegó a ejecutarse (una orden vacía o no válida, el programa que falta, el tope de 600 s, un error del sistema, o ningún resultado guardado). Un 124 o un 127 de la propia orden es falla. El ejecutor lo dice con Result.ran
>
> **Motivo:** P11 y R-07. Antes, 124 y 127 se clasificaban por el código y no por su origen (hallazgo I3 de revisor-plan)
>
> **Alternativas:**
> - Clasificar por el código de salida, como antes

Veredicto: aceptada

### T-18-D4

- Tarea: T-18 · Decidida por: pedro · Reversibilidad: dificil · Impacto: alto

> **Decisión:** El YAML del N.1 es docs/specs/hito-N/correccion.tareas.yaml, con hito N, título «Hito N.1 — Corrección», una tarea por ✅ que falla con id T-(máximo del hito + k), rama fix/hN.1-vk y el campo opcional nuevo comprobacion en tareas.schema.json. Solo lo escribe el camino de Actions (informe --datos)
>
> **Motivo:** P3 y P14. No cambia el hito más alto, los ids no chocan con los del hito y siguen igual al reescribirlo. Coste para T-19, en su anexo, porque siete lectores buscan la tarea en hito-N.tareas.yaml
>
> **Alternativas:**
> - Un hito-N.1.tareas.yaml, que no cabe en el esquema (hito es entero)
> - Ids desde T-01, que chocarían con las marcas de los issues del hito N

Veredicto: aceptada

### T-18-D5

- Tarea: T-18 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La sesión de cerrar no lee GitHub. Un paso del workflow, con token de solo lectura, ejecuta informe N --recoger antes de la sesión, y la sesión escribe el informe con informe N --datos, sin red. Las ✅ se ejecutan una a una con informe N --comprobacion Vk, que guarda su resultado
>
> **Motivo:** Hallazgos B1 e I2 de revisor-plan. La barrera de la sesión no tiene red ni GH_TOKEN, y una llamada a Bash dura como mucho 900 s, sin segundo plano
>
> **Alternativas:**
> - Dar a la sesión un token de lectura, que rompe la barrera de T-06

Veredicto: aceptada

### T-18-D6

- Tarea: T-18 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** informe --recoger solo guarda lo que escribió un autor de confianza o lo que lleva la marca de la App (con su id), es decir, métricas de los PR, decisiones marcadas por el revisor, comentarios metricas y avisos de presupuesto cuyo día da la huella de su marca
>
> **Motivo:** A3. A la sesión no llega texto de terceros
>
> **Alternativas:**
> - Filtrar solo por el login de la App

Veredicto: aceptada

### T-18-D8

- Tarea: T-18 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Las marcas del «Request changes» de Pedro, una por línea (Vk al siguiente hito, relanzar, pasa o falla; Ak acepto o rechazo), se aplican todas o ninguna. Toda línea que empieza por V o A y una cifra, con viñeta o sin ella, es una marca, y si no encaja es un error. Al siguiente hito solo vale para una falla; relanzar, pasa y falla, para una no-ejecutada. Las citas y el código no son marcas
>
> **Motivo:** P4, P16, R-05 y R-27, y el hallazgo I6 de revisor-plan (una marca mal escrita no se pierde sin aviso)
>
> **Alternativas:**
> - Aplicar las válidas y avisar de las demás
> - Que el modelo interprete el texto libre

Veredicto: aceptada

### T-18-D9

- Tarea: T-18 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Los ajustes tienen una línea con marca menairos:ajuste en la sección «Ajustes propuestos», que llenará el script de T-19. Un ajuste aceptado se escribe en menairos.toml por líneas, sin dependencias nuevas, solo con valores escalares; el resultado tiene que ser exactamente el anterior con los aceptados y cumplir el esquema (change_problems, que reutilizará --aprobar). El que no se cita queda rechazado
>
> **Motivo:** P10 y P16, y el hallazgo M8 de revisor-plan (se crea la tabla que falta)
>
> **Alternativas:**
> - Añadir tomlkit
> - Reescribir el fichero entero desde el TOML leído, perdiendo sus comentarios

Veredicto: aceptada

### T-18-D10

- Tarea: T-18 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El corregir del PR de cierre sigue el «Request changes» de Pedro, que sesion cambios --revision vuelve a comprobar por la API (el PR de cierre de la App de este repo, la cuenta del dueño por login, tipo e id, CHANGES_REQUESTED y la cabeza actual), porque el workflow_dispatch que lo pide lo puede lanzar a mano cualquiera con escritura
>
> **Motivo:** P5 y A2
>
> **Alternativas:**
> - Fiarse del filtro del job que recibe pull_request_review

Veredicto: aceptada

### T-18-D12

- Tarea: T-18 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** sesion cerrar decide con sweep_closing.decide (la misma función que el repaso) desde el evento y desde el repaso, dentro del grupo del hito, y solo con relanzar escribe la marca de lanzamiento. Un issue que no es una tarea publicada, como el seguimiento al fusionarse el PR de cierre, no lanza nada. No hay entradas de modelo y esfuerzo
>
> **Motivo:** Plan, punto 9 y «Diferencias con las notas». Decidir otra vez dentro del grupo evita que el repaso y el evento no coincidan
>
> **Alternativas:**
> - Pasar desde el repaso el intento, el modelo y el esfuerzo

Veredicto: aceptada

### T-19-D2

- Tarea: T-19 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Dos caminos según el ruleset de main. Si exige politica, el automático (PR de cierre de la App, N.1 del YAML del PR, aprobación vigente con pr_policy.decide); si no, el del H0 (PR local, N.1 de los [!], sin aprobación). Una regla ilegible (403) para
>
> **Motivo:** 3.ª validación, R-01 y R-27; P14. Sin las reglas no se sabe qué checks exigir ni si hace falta la aprobación
>
> **Alternativas:**
> - Decidir el camino por modo.defecto de menairos.toml
> - Seguir con el aviso del H0 y exigir solo ci

Veredicto: aceptada

### T-19-D3

- Tarea: T-19 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** En el camino automático solo cuentan los checks obligatorios del ruleset, cada uno el más reciente con su nombre y de la App que dice su integration_id, en success; revision vale también en neutral (R-37). skipped no vale. En el camino del H0 sigue P14 de T-25 (cualquier check en rojo para)
>
> **Motivo:** P2. Un revisar cortado y recuperado deja en la misma cabeza jobs de Actions en rojo (publicar y sesion en el
>
> **Alternativas:**
> - Mantener P14 en los dos caminos
> - Aceptar success, skipped y neutral como GitHub

Veredicto: aceptada

### T-19-D4

- Tarea: T-19 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Justo antes del PUT, --aprobar relee el PR (misma cabeza), los checks obligatorios y, en automático, pr_policy.decide con head_of = la punta de origin/main traída antes; fusiona con sha = esa cabeza. Un 409 para con cabeza-cambiada y un 405 con no-fusionable, sin escribir nada más
>
> **Motivo:** Nota de Pedro (su credencial es excepción del ruleset en modo pull_request) y hallazgos I1 e I2 de revisor-plan. Sin head_of, main sería la cabeza y cualquier aprobación vieja valdría
>
> **Alternativas:**
> - Comprobar solo antes de la primera escritura

Veredicto: aceptada

### T-19-D5

- Tarea: T-19 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Nada se escribe en GitHub antes de la fusión, también en el camino del H0. Los issues de correcciones, del N.1 y de lecciones, la marca, la etiqueta, la Release y el dispatch van detrás del PUT; repetir tras la fusión sigue el camino «PR fusionado» de T-25
>
> **Motivo:** P16. Con un check en rojo, sin aprobación o con un 409 no queda nada creado
>
> **Alternativas:**
> - El orden del H0, con los issues antes de la fusión

Veredicto: aceptada

### T-19-D7

- Tarea: T-19 · Decidida por: pedro · Reversibilidad: dificil · Impacto: alto

> **Decisión:** La marca de publicación completa del N.1 va en la descripción del milestone «Hito N.1 — Corrección», escrita la última por --aprobar con la credencial de Pedro, con la huella (16 hex de SHA-256) de la lista ordenada «id rama» de las tareas del YAML. Completa = todas las tareas con su issue de confianza en ese milestone, el milestone creado por la cuenta de Pedro (login entero en ASCII y tipo User) y la marca con la huella del YAML del disco
>
> **Motivo:** P4 y los hallazgos M6 de revisor-plan y el de la huella por bytes. Cada issue listado trae milestone.description y milestone.creator, así que leerla no cuesta ninguna llamada
>
> **Alternativas:**
> - Un comentario de Pedro en el issue de seguimiento, que ya está cerrado
> - La huella de los bytes del YAML

Veredicto: aceptada

### T-19-D8

- Tarea: T-19 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Una función común (task_files.py) carga las tareas de un hito y las de su N.1, del disco o de un commit, cada una con su ruta. La usan contexto, identity (politica, la fusión, revisar, corregir), lo crítico, dependents y el título del squash, el publicador, la sincronización, el estado (con la puerta de la publicación completa), la validación de decisiones y el hook de inicio de sesión, que busca la rama en los dos ficheros de todos los hitos. spec publicar no toma por huérfanos los issues del otro fichero
>
> **Motivo:** Lo que dejó T-18 «Para T-19» y el hallazgo M7 de revisor-plan
>
> **Alternativas:**
> - Un hito-N.1.tareas.yaml, que no cabe en el esquema (T-18-D4)

Veredicto: aceptada

### T-19-D9

- Tarea: T-19 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El cambio de menairos.toml en la rama de cierre tiene que ser exactamente el de los aceptados (change_problems contra el de main). En automático, los aceptados son la unión de las líneas «Ak acepto» de los «Request changes» de la cuenta de Pedro, leídas solo por su gramática, y tienen que coincidir con los estado=aceptado del informe; las marcas «al siguiente hito» y «juzgada por Pedro» de los registros también tienen que salir de sus revisiones. En el camino del H0, los aceptados son los del informe
>
> **Motivo:** R-04, P10 y el hallazgo I3 de revisor-plan (parse valida contra un estado que cambia entre rondas). Falla cerrado en los dos sentidos
>
> **Alternativas:**
> - Repetir las revisiones con parse sobre un estado que evoluciona
> - Leer los aceptados del informe también en automático

Veredicto: aceptada

### T-19-D10

- Tarea: T-19 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** En el camino automático el YAML del N.1 del PR tiene que ser exactamente closing_n1.correction de los registros del informe (o no existir sin fallos que cuenten); en el del H0 no puede haberlo, y --aplicar-marcas en un proyecto manual no lo escribe. El lector del informe acepta una ✅ [ ] con falla (automático) o con «falla · al siguiente hito» (H0) sin C03, y para con no-ejecutada en los dos caminos
>
> **Motivo:** Lo que dejó T-18 «Para T-19» (C03) y el hallazgo I4 de revisor-plan (N.1 doble en manual)
>
> **Alternativas:**
> - Publicar el YAML tal como llegue

Veredicto: aceptada

### T-20-D10

- Tarea: T-20 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El «Request changes» del PR de cierre lanza el workflow_dispatch de la corrección con el token de la App y solo permission-actions en escritura, desde un reutilizable nuevo (pedir-correccion-cierre.yml) al que llama el fino cerrar. allowed_bots de sesion.yml sigue siendo solo menairos-agente[bot]
>
> **Motivo:** En la demo, el dispatch con el GITHUB_TOKEN dio como actor a github-actions[bot] y claude-code-action rechazó la sesión de corregir antes de empezar. Con la App como actor, el dispatch lo acepta la lista que ya existe
>
> **Alternativas:**
> - Añadir github-actions[bot] a allowed_bots, que amplía la confianza de todas las sesiones
> - Dejar la corrección del cierre solo con el dispatch a mano de Pedro

Veredicto: aceptada

### T-20-D11

- Tarea: T-20 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La App menairos-agente pasa a tener Actions en lectura y escritura. Con ese permiso puede lanzar cualquier workflow de los repos donde está instalada. El token dura el job, pide solo ese permiso y solo para el repo que lo pide
>
> **Motivo:** La API de «Create a workflow dispatch event» exige el permiso «Actions» de repositorio en escritura. Subirlo y aceptarlo en cada instalación lo hace Pedro en la web
>
> **Alternativas:**
> - Un dispatch con la cuenta de Pedro, que no es automático

Veredicto: elevar-a-adr

## Validación funcional

El agente ha ejecutado cada ✅: `[x]` es que su orden pasó. Las 👁 son tuyas: marca `[x]` lo que funciona (con un matiz, añade `nota: …` detrás), o cambia `[ ]` por `[!]` y añade `fallo: …` con lo que has visto.

En el PR de cierre de Actions, marca cada ✅ por su id en tu «Request changes»: `V2: al siguiente hito` para una que falla, y `V3: relanzar`, `V3: pasa` o `V3: falla` para una no-ejecutada.

- [x] ✅ `/preparar-entorno` en modo automático crea el repo con la App, el secreto y el ruleset (`ci` de GitHub Actions, `revision` y `politica` de la App, y CodeQL); `--comprobar` en verde — `menairos entorno --comprobar --raiz ../menairos-demo-h1`
  Comprobación `V1`: pasa <!-- menairos:comprobacion id=V1 resultado=pasa -->
- [x] ✅ Una tarea normal: el orquestador la lanza, el publicador abre el PR, los tres checks salen en verde y la fusión automática la fusiona sin Pedro — `uv run pytest tests/demo/test_h1_fusion_automatica.py`
  Comprobación `V2`: pasa <!-- menairos:comprobacion id=V2 resultado=pasa -->
- [x] 👁 Una tarea crítica: `politica` retiene el PR y se lo asigna a Pedro; con su `aprobado-pedro`, se fusiona.
- [x] 👁 Un escalado provocado: Pedro lo responde desde el móvil y quita `necesita-pedro`; la tarea se relanza y la decisión queda como «decidido por Pedro».
- [x] 👁 Pedro pone `MENAIROS_PAUSA` mientras corre la tercera tarea; tras la fusión de su PR, la quita y lanza el orquestador con `workflow_dispatch` (2.ª validación, R-20).
- [x] ✅ Con `MENAIROS_PAUSA` el orquestador no lanza nada; al quitarla, sigue donde estaba — `uv run pytest tests/demo/test_h1_pausa.py`
  Comprobación `V3`: pasa <!-- menairos:comprobacion id=V3 resultado=pasa -->
- [x] 👁 La tabla de estado del issue de seguimiento está al día durante todo el hito.
- [x] ✅ `cerrar` prepara el informe con las métricas, y la comprobación sembrada sale como fallo — `uv run pytest tests/demo/test_h1_cerrar.py`
  Comprobación `V4`: pasa <!-- menairos:comprobacion id=V4 resultado=pasa -->
- [x] 👁 `/cerrar-hito 1 --aprobar` en el repo de la demo (su hito 1), lanzado por Pedro: fusiona, etiqueta, publica la Release y crea el N.1.
- [x] ✅ El N.1 corrige el fallo sin Pedro — `uv run pytest tests/demo/test_h1_n1.py`
  Comprobación `V5`: pasa <!-- menairos:comprobacion id=V5 resultado=pasa -->

## Métricas

20 tareas; 20 con PR, de ellos 31 fusionados. PR descartados por su autor o su rama: 0.

| Tarea | PR | Estado | Abierto → fusionado | Plan aprobado | N3 | Rondas | Ajustes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| T-01 | [#95](https://github.com/pdromer0/menairos/pull/95) | fusionado | 3:33:24 | 2026-12-05T12:13:34Z | 2 min 48 s (una sola) | 0 | no |
| T-02 | [#100](https://github.com/pdromer0/menairos/pull/100) | fusionado | 0:14:47 | 2026-12-06T09:47:59Z | 249 s (4 min 9 s) | 0 | no |
| T-03 | [#98](https://github.com/pdromer0/menairos/pull/98) | fusionado | 1:26:54 | 2026-12-05T18:56:38Z | 2 min 55 s | 0 | no |
| T-04 | [#96](https://github.com/pdromer0/menairos/pull/96) | fusionado | 0:07:15 | 2026-12-05T16:41:43Z | 164 s | 0 | no |
| T-05 | [#97](https://github.com/pdromer0/menairos/pull/97) | fusionado | 0:09:16 | 2026-12-05T17:46:56Z | 3 min 22 s | 0 | no |
| T-05 | [#99](https://github.com/pdromer0/menairos/pull/99) | fusionado | 11:13:09 | ilegible | 2 min 22 s | 0 | sí |
| T-06 | [#101](https://github.com/pdromer0/menairos/pull/101) | fusionado | 0:28:07 | 2026-12-06T11:24:05Z | 152 s | 0 | no |
| T-06 | [#102](https://github.com/pdromer0/menairos/pull/102) | fusionado | 2:02:45 | 2026-12-06T17:54:12Z | 157 s | 0 | sí |
| T-07 | [#103](https://github.com/pdromer0/menairos/pull/103) | fusionado | 7:19:10 | 2026-12-06T22:46:23Z | 171 s (163 s tras los ajustes) | 0 | sí |
| T-08 | [#104](https://github.com/pdromer0/menairos/pull/104) | fusionado | 0:40:12 | 2026-12-07T07:36:02Z | 209 s | 0 | no |
| T-08 | [#105](https://github.com/pdromer0/menairos/pull/105) | fusionado | 0:04:46 | 2026-12-07T07:36:02Z | 212 s | 0 | no |
| T-09 | [#106](https://github.com/pdromer0/menairos/pull/106) | fusionado | 0:35:56 | 2026-12-07T12:00:30Z | 256 s | 0 | sí |
| T-09 | [#107](https://github.com/pdromer0/menairos/pull/107) | fusionado | 0:09:14 | 2026-12-07T12:00:30Z | 257 s | 0 | no |
| T-10 | [#108](https://github.com/pdromer0/menairos/pull/108) | fusionado | 1:34:50 | 2026-12-07T15:45:48Z | 231 s | 0 | no |
| T-10 | [#109](https://github.com/pdromer0/menairos/pull/109) | fusionado | 12:37:13 | 2026-12-07T15:45:48Z | ilegible | 0 | sí |
| T-10 | [#110](https://github.com/pdromer0/menairos/pull/110) | fusionado | 1:39:36 | 2026-12-07T15:45:48Z | 195 s | 0 | no |
| T-11 | [#112](https://github.com/pdromer0/menairos/pull/112) | fusionado | 0:04:00 | 2026-12-08T17:58:08Z | 4 min 13 s | 0 | no |
| T-11 | [#113](https://github.com/pdromer0/menairos/pull/113) | fusionado | 1:38:30 | 2026-12-08T17:58:08Z | 3 min 46 s | 0 | no |
| T-12 | [#111](https://github.com/pdromer0/menairos/pull/111) | fusionado | 0:31:58 | 2026-12-08T15:48:21Z | 193 s | 0 | no |
| T-13 | [#117](https://github.com/pdromer0/menairos/pull/117) | fusionado | 0:04:04 | 2026-12-09T18:52:11Z | 3 min 46 s | 0 | no |
| T-13 | [#118](https://github.com/pdromer0/menairos/pull/118) | fusionado | 0:05:42 | 2026-12-09T18:52:11Z | 4 min 32 s | 0 | no |
| T-14 | [#114](https://github.com/pdromer0/menairos/pull/114) | fusionado | 0:11:55 | 2026-12-09T12:26:54Z | 209 s | 0 | no |
| T-14 | [#115](https://github.com/pdromer0/menairos/pull/115) | fusionado | 0:15:08 | 2026-12-09T12:26:54Z | 254 s | 0 | no |
| T-15 | [#119](https://github.com/pdromer0/menairos/pull/119) | fusionado | 1:49:30 | 2026-12-10T12:06:58Z | ilegible | 0 | no |
| T-16 | [#116](https://github.com/pdromer0/menairos/pull/116) | fusionado | 0:05:26 | 2026-12-09T17:05:48Z | 209 s | 0 | no |
| T-17 | [#120](https://github.com/pdromer0/menairos/pull/120) | fusionado | 0:05:33 | 2026-12-10T14:48:33Z | 222 s | 0 | no |
| T-18 | [#121](https://github.com/pdromer0/menairos/pull/121) | fusionado | 0:05:37 | 2026-12-10T16:49:41Z | 5 min 27 s | 0 | no |
| T-18 | [#122](https://github.com/pdromer0/menairos/pull/122) | fusionado | 0:05:40 | 2026-12-10T16:49:41Z | 335 s (5 min 35 s), en verde | 0 | no |
| T-19 | [#123](https://github.com/pdromer0/menairos/pull/123) | fusionado | 0:05:10 | 2026-12-14T13:01:19Z | 3 min 57 s | 0 | no |
| T-19 | [#124](https://github.com/pdromer0/menairos/pull/124) | fusionado | 0:05:24 | 2026-12-14T13:01:19Z | 4 min 42 s | 0 | no |
| T-20 | [#125](https://github.com/pdromer0/menairos/pull/125) | fusionado | 0:25:25 | 2026-12-14T18:53:38Z | 5 min 19 s | 0 | no |

## Consumo y guardarraíles

Ninguna sesión con métricas.

**Presupuesto del día**

Ningún aviso.

**Hito**

Sin disparo: 0 sesiones de las tareas.

## Desviaciones y pendientes

**T-01 · Pendiente**

> - Sin comprobar: si `marketplace remove` quita también las instalaciones de proyecto, y cómo pasa de
>   versión un proyecto con `ref` en su `.claude/settings.json`.
> - En `abiertas.md` siguen con plazos pasados el CI que valida la especificación, los plugins de
>   claude.ai y el *sandbox* de Codex (T-01-D5).

**T-04 · Pendiente**

> - **Para T-05:**
>   - el publicador neutraliza cualquier `<!-- menairos` en los textos que publica (T-04-D4);
>   - cada grupo de textos va en su propio comentario: plan y escalado juntos no caben;
>   - la reserva de 3 535 no cubre transformaciones línea a línea;
>   - completa la línea «PR abierto» del cuerpo;
>   - el criterio 5 de T-04 (`issue` es el de seguimiento) solo lo puede probar T-05, contra sus
>     entradas.
> - **Para T-06 y T-08:** el paso que completa el fichero lo valida con `salida validar --sesion` y
>   escribe `metricas` (T-06) y `revision.sha` (T-08) en otro fichero, fuera de la carpeta de la
>   sesión, que es el único que sube el artefacto. Si no pasa, no sube `salida.json`. T-06 lo
>   necesita aunque escriba `metricas: null` (T-04-D1, T-04-D11).
> - **Para T-06 y T-15:** con más de 10 modelos, un nombre de más de 100 caracteres o un decimal,
>   se recortan o pasa a `null`.
> - **Para T-02:** el `$id` de `salida` apunta a `main` (T-04-D3).

**T-05 · Pendiente**

> - **Para T-03:** la marca es la de `app_comments.read_mark`; los ids de la App en `is_trusted` los
>   usará también la idempotencia del publicador.
> - **Para T-06:**
>   - el artefacto es una carpeta con `salida.json` y, si hay rama, `rama.bundle`
>     (`git bundle create rama.bundle refs/heads/<rama>`, una sola ref);
>   - `--main` sale de un paso anterior a la sesión;
>   - el job que llama al publicador lleva `if: always()`;
>   - el `./` anidado del workflow reutilizable, por verificar en real.
> - **Para T-10:** el job de fusión fija `commit_title` y `commit_message` del *squash*, para que las
>   palabras de cierre de los commits no cierren issues. `corregir` necesita `--cabeza` (también en
>   T-14).
> - **Para T-12:** la marca del issue de seguimiento, para exigirla con la tarea `cierre`.
> - **Para T-14, T-15 y T-16:** el escalado ya está completo; las métricas son básicas; `texts()`
>   devuelve los textos partidos, y `salida.json` no dice si el plan de un `fallo` llegó a aprobarse.

**T-05 · Pendiente**

> - **Para T-06:**
>   - la primera ejecución real de `publicar.yml` (`job.workflow_sha`, `uv sync` en el runner, la
>     descarga sin artefacto y el token);
>   - el job que lo llama lleva `if: always()` y pasa `app-client-id: ${{ vars.MENAIROS_APP_CLIENT_ID
>     }}`, el secreto `MENAIROS_APP_PRIVATE_KEY` y el nombre del artefacto.
> - **Para T-08:**
>   - `menairos informe` lee la línea «Decisiones marcadas:» del comentario de revisión (T-05-D21);
>   - valorar pasar también el `sha` revisado como entrada del workflow (hallazgo de la revisión).
> - **Para T-10:** si recrea `revision` con el veredicto conservado, que su `external_id` no tenga la
>   forma `ejecucion.intento.huella`, o que respete el orden de T-05-D28.
> - **Para T-18:** `cerrar` llama al publicador con `--tarea cierre` y el issue de seguimiento.

**T-03 · Pendiente**

> - **Para T-05 (2.ª parte):** `_open_pulls` toma como suyo cualquier PR abierto de la rama, sin
>   `is_trusted`. Los otros lectores de PR lo piden.
> - **Para T-11, T-12 y T-13:** un comentario nuevo de la App (avisos, seguimiento, escalado de un
>   cierre) lleva la marca de `app_comments`, con su tipo en `KINDS`; sin ella, `contexto` lo descarta.
> - **Sin tarea:** `spec publicar` lee las marcas de tarea de issues de cualquiera, sin `is_trusted`.
>   `app_step` dice a cada dueño que cree «su» App `menairos-agente`, pero el nombre es único en
>   GitHub. El cuerpo de un PR de la App llega al modelo sin marca.

**T-02 · Pendiente**

> - **Para el cierre del H1:** `docs/versiones.md` de la v3.1.0 tiene que decir que los proyectos ya
>   generados no reciben solos los `deny` nuevos ni `siguiente.md`: `entorno --comprobar` los lista y
>   `entorno repo` nunca sobrescribe. Y que la v3.1.0 sube sus versiones juntas, con el `$id` (nota 3).
> - **Resuelve el pendiente de T-01** (T-01-D5): las tres preguntas de `abiertas.md` con plazos pasados.

**T-06 · Pendiente**

> - **Para la 2.ª parte:** `automatico.md` con `revisor-plan` en primer plano (en V4 el subagente se
>   lanzó en segundo plano y la sesión acabó sin su resultado), sin `Glob` (no está) y con `git add`
>   por rutas; el bundle rechaza los ficheros que crea el *sandbox* (D15); averiguar de dónde salen
>   `node_modules`, `package.json` y `bunfig.toml`; la N2 dio error con `git add` y quedó en verde;
>   comprobar que `ruff format` desde Bash puede reescribir un fichero del repo (V10: `scripts/n2.sh`
>   es de solo lectura).
> - **Para T-07:** repetir V4 al cambiar la versión de la acción.
> - **Para T-08:** con `ref` a una rama ajena, `uv sync` ejecuta su *backend* de build fuera del
>   *sandbox*.
> - **Sin probar:** dos sesiones a la vez (disparador de «Paralelismo 2» en `hitos.md`).

**T-06 · Pendiente**

> - **Para T-07:** el generador de finos escribe las tres llamadas por `@SHA`, con `fromJSON` en los
>   números. Repetir V4, V11 y V12 si cambia la acción o Claude Code. `publicar.yml` no escribe
>   `job.workflow_sha` en el log.
> - **Para T-08 y T-18:** `sesion.yml` solo admite `implementar`; `revisar` necesita que `completar`
>   escriba `revision.sha`.
> - **Para T-16:** reutilizar el plan de un intento anterior (D32).
> - **Para T-16:** `contexto` rebaja a `high` y avisa; `preparar` ya lo hace en Actions (D36), y su
>   comprobación sobra cuando lo haga `contexto` (que no avisen dos veces).
> - **Para T-11:** `preparar` (o el orquestador) no lanza una tarea cuyo modo efectivo no sea
>   automático; hoy la lanza igual (D33).
> - **Sin tarea:** las 13 denegaciones de `dontAsk` de la E1 no salen en el log sin la salida
>   completa; `uv run python` lee lo de root (sin secretos); una sesión cortada no deja
>   `execution_file`, y el job de la sesión queda en rojo por el `init`.
> - **`menairos-prueba`:** el PR #22 queda para Pedro; el #21 lleva el fino al SHA definitivo y lo
>   fusiona Pedro al final.

**T-07 · Pendiente**

> - **`menairos-prueba`:** tras la fusión, el PR de `chore/t07-fino-generado` con `--ref` al commit de
>   squash de T-07 (D8) y `[modo] defecto = "automatico"`, sin el que su fino daría «no aplica» al
>   faltar (D19). `chore/t07-version-publicada` (R2) no se fusiona.
> - **Para T-08:** hasta que se fusione ese PR, `entorno --comprobar` en `menairos-prueba` da el
>   conflicto del fino escrito a mano. `revisar` añade su entrada a `THIN_WORKFLOWS`.
> - **Sin probar en Actions:** «versión publicada y SHA igual», hasta la v3.1.0.
> - **Sin tarea:** `milestone_closing._tag_commit` repite lo que ahora hace `menairos_ref.tag_commit`.

**T-08 · Pendiente**

> - **Para la 2.ª parte:**
>   - `sesion.yml` con `revisar`;
>   - `preparar-revision.yml`, el fino en `THIN_WORKFLOWS` y su `--comprobar`;
>   - `publicar.yml` con la entrada `revisada`;
>   - la skill `revisar` y el agente `revisor-pr`;
>   - las ejecuciones E0 a E4 en `menairos-prueba`;
>   - comprobar en real que la sesión puede escribir `salida.json` y que `checks: read` basta.
> - **Para T-10:**
>   - actualizar la rama y volver a crear `revision` en la cabeza nueva con el veredicto conservado
>     (`same_own_diff`, `last_review` y el `external_id` del pendiente de T-05);
>   - los tests de los dos órdenes en su job. Hasta T-10, la cabeza actualizada queda sin
>     `revision`.
> - **Para T-12:** con la marca del issue de seguimiento, la puerta y el publicador la exigen en el
>   PR de cierre.

**T-08 · Pendiente**

> - **Para T-10:**
>   - la primera revisión con el bot como actor: aquí siempre fue Pedro, y `allowed_bots` (solo
>     `menairos-agente[bot]`) está en `sesion.yml` desde T-06, con su test;
>   - qué tipo de actor casa con los pushes de la App, por si algún día se restringe el actor;
>   - con un evento de PR, la acción copia los ficheros del PR en `.claude-pr/`: `corregir` no debe
>     correr con un evento de PR, o su bundle debe excluir `.claude-pr/`;
>   - volver a crear `revision` en la cabeza que actualiza `update-branch` (E2).
> - **Sin tarea:** cada sesión tuvo 2 denegaciones de `dontAsk` (en la E1, la E3 y las dos de la E4).
>   Sin `show_full_output` no se ve cuáles: el fino no lo expone, y no impidieron revisar.
> - **`menairos-prueba`:** el PR #22 queda abierto, con el commit sembrado (lo cierra Pedro). Tras la
>   fusión, un PR regenera los finos con `--ref` al commit de squash, como en T-07.

**T-09 · Pendiente**

> - **Para la 2.ª parte:**
>   - el workflow `calcular-politica.yml` y el fino `politica.yml`, con su política de Actions y la
>     comprobación ampliada (P1);
>   - el permiso de la asignación, medido en A0 (`menairos-prueba` #28, P2);
>   - si `PATCH` cambia la conclusión de un check ya completado (E2 y E3);
>   - si la actividad llega a tiempo (E1 a E5).
> - **Para T-10:** llamar a `pr_policy.decide` justo antes del `PUT`. Los PR que no son de la App no
>   reciben `politica`.

**T-09 · Pendiente**

> - **Para T-10:**
>   - el ruleset exige `politica` de la App, y `pr_policy.decide` se llama justo antes del `PUT`;
>   - los PR que no son de la App no reciben `politica`;
>   - si falla la instalación de la CLI, el job no puede escribir el `failure`.
> - **Sin probar en real:** el camino de `--fallo` y el filtro de la rama base, que llegaron con la
>   revisión, después de `f8a7f0f`.
> - **`menairos-prueba`:**
>   - el PR #30 queda abierto, y lo cierra Pedro;
>   - tras la fusión, un PR regenera los finos con `--ref` al commit de squash y quita
>     `t09-asignar.yml`.

**T-10 · Pendiente**

> - **Para la 2.ª parte:** las rondas y la reserva (`reserva` ya está en `KINDS`), `corregir` en la
>   CLI y en `automatico.md`; hoy `cambios-pedidos` y un conflicto solo se informan.
> - **Para la 3.ª parte:** los workflows, el fino, V0 a V6 y E0 a E5, y el ruleset de
>   `menairos-prueba` con el OK de Pedro. Los textos del 422 de conflicto y del de un workflow en
>   `main` son supuestos del doble hasta V4 y E4.
> - **Para T-11 y T-13:** entrar en `menairos-pr-N` con `queue: max`; la red de seguridad cubre el
>   PR en verde que se queda atrás y los conflictos que esperan (D12).
> - **Para T-19:** el `PUT …/merge` con la credencial de Pedro, que es excepción del ruleset, puede
>   saltárselo sin pedirlo; `--aprobar` ya comprueba los checks él mismo.

**T-10 · Pendiente**

> - **Para la 3.ª parte:** `sesion.yml` con `corregir` (la lista cerrada de eventos, `ref` en
>   `main`, la cabeza como ref local y `cambios.json`), `publicar.yml` con `cabeza`, el fino y
>   `fusionar.yml`, y las pruebas reales. En `menairos-prueba`, el arnés `t10-eventos.yml` está en el
>   PR #33 (de Pedro).
> - **Para T-14:** el escalado de la tercera ronda y el de intentos agotados son de texto fijo; un
>   repo de una organización nunca tiene un escalado respondido (falla cerrado, como `politica`).
> - **Para T-13 y T-16:** `--relanzar` ya aplica un relanzamiento por ronda; T-16 fija el resto de la
>   política (el escalón de modelo y el resumen de lo intentado).

**T-10 · Pendiente**

> - **Para T-13:** CodeQL como último check, de punta a punta (ver E2). Un PR en verde que se queda
>   atrás porque otro llega a `main` no recibe ningún evento. Un conflicto que aparece con el
>   `check_run` de CodeQL como último evento, o con `mergeable: null` tras releer, espera al
>   repaso.
> - **Para T-11 y T-13:** quien escriba reservas entra en el grupo `menairos-pr-N` con `queue: max`;
>   si no, sus evaluaciones pendientes cancelan las de la fusión.
> - **Para T-14:** la ronda 2 y el escalado de la tercera no se han visto en real, solo con el doble.
> - **Para T-15:** la lista de denegaciones de una sesión. Las sesiones de las pruebas tuvieron 5
>   (E1), 2 (E4) y 4 (E5), y el log solo da el número. Propuesta: `menairos salida completar` copia
>   a `salida.json` solo el nombre de la herramienta de cada denegación, sin su entrada, y el
>   comentario de métricas lo muestra.
> - **En `menairos-prueba`, tras la fusión:** un **PR de Pedro** que fija los finos al commit de
>   squash de T-10 (con `checks: read` en el job `sesion` de los tres) y quita `t10-eventos.yml` y
>   `t10-pr.yml`. No se lanza ninguna prueba mientras los finos apunten a esta rama ya borrada.
> - **Credencial:** `CLAUDE_CODE_OAUTH_TOKEN` caduca sin aviso, y la sesión muere en 2 s sin decir
>   por qué. Hoy solo se nota porque no se cargan las skills de la cuenta. Es un candidato para el
>   diagnóstico de T-15.

**T-12 · Pendiente**

> - **Para T-11:**
>   - asegurar el seguimiento (`menairos seguimiento --aplicar`) antes de su primer aviso, y escribir
>     en él dentro del grupo `menairos-seguimiento` con `queue: max`;
>   - «presupuesto agotado» en los avisos de la tabla, con su forma de contar las sesiones, y los
>     comentarios que notifican, con su tipo en `KINDS`;
>   - qué tareas no lanza (`codex`, modo no automático) cuentan para «hito parado».
> - **Para T-18 y T-19:** el publicador escribe `## Closes #N` con el seguimiento en el PR de cierre,
>   así que su fusión lo cierra.
> - **Límite conocido:** un PR cerrado sin fusionar no refresca la tabla hasta el siguiente evento.
> - **En `menairos-prueba`, tras la fusión:** un **PR de Pedro** que fija `seguimiento.yml` al commit
>   de squash de T-12. Hasta entonces apunta a la rama de la tarea, que se borrará.

**T-11 · Pendiente**

> - **Para la 2.ª parte:**
>   - el job `tope` de `sesion.yml`, `orquestar.yml` y el fino `orquestador`;
>   - los finos que llaman a `sesion.yml` regenerados con `actions: read`;
>   - `seguimiento` con `orquestador`;
>   - el manual y las pruebas reales R1 a R6.
> - **Límites:**
>   - el recuento cuesta del orden de 140 llamadas en un día cargado, frente a 1 000 por hora;
>   - no ve la reejecución manual de una ejecución creada hace más de un día;
>   - solo cuenta Actions: las sesiones locales gastan la misma suscripción y no cuentan, así que
>     `sesiones_dia` limita el gasto del automático, no el total (decisión de Pedro; `abiertas.md`).
> - **Para T-14:** que la respuesta de Pedro llegue a `corregir` y al `implementar` relanzado (R-12,
>   `entradas`, `automatico.md`) y el recorrido completo con el PR abierto (T-11-D11).
> - **Para T-13:** entrar en `menairos-plaza` para elegir y usar `siguiente` y `consumo dia`.
> - **Para T-15:** `aviso_presupuesto_pct` (T-11-D9).

**T-11 · Pendiente**

> - **En `menairos-prueba`, tras la fusión:** un **PR de Pedro** que fija los seis finos al commit de
>   squash de T-11, sin ninguna prueba entre medias. La pausa sigue puesta.
> - **Lección:** una prueba que pide un cambio de Pedro antes de la fusión necesita retener el PR
>   (crítica o `rutas_protegidas`): `revisar` y `fusion` lo fusionan en minutos.
> - **Límite:** relanzar a mano un `sesion` fallido copia la salida de `tope` y se salta el recuento
>   (solo puede hacerlo Pedro).
> - **Para T-13:** `menairos-plaza`, `siguiente` y `consumo dia`; el `en-curso` sin ejecución viva
>   (también tras un `preparar` caído).
> - **Para T-14:** la respuesta de Pedro en `corregir` y en el `implementar` relanzado (D11).
> - **Para T-15:** `aviso_presupuesto_pct` (D9).

**T-14 · Pendiente**

> - **En `menairos-prueba`:** nada. Los finos ya apuntan al squash de la 1.ª parte, y esta parte no
>   cambia código. La pausa sigue puesta.
> - **Límites:**
>   - si una reacción cambia `updated_at`, sin medir (V1). Si lo cambiara, una reacción de Pedro a su
>     respuesta tras quitar la etiqueta la invalidaría y se le volvería a preguntar (falla cerrado);
>   - un comentario borrado no se ve: si Pedro borra su última respuesta, la anterior pasa a valer.
> - **Para T-13:** el escalado de un cierre fallido en el seguimiento puede leer su respuesta con
>   `escalation.read`.
> - **Para T-16:** la política de intentos sigue siendo la de T-10-D27.

**T-16 · Pendiente**

> - **Para T-13 (el repaso):**
>   - llama a `attempts.read` y `attempts.decide(…, unaccounted=N)` con los intentos que murieron sin
>     comentario (los cuenta de las ejecuciones), y a `escalation_text` para el escalado por fallos;
>   - `retry_step(papel, fallos, base)` da el modelo y el «otro enfoque» de `corregir`, `revisar` y
>     `cerrar` con los fallos de la ronda; `fusionar.yml` aún lee `modelo.implementacion` sin escalón;
>   - «cuando vuelve» la cuota es el siguiente repaso, y cada lanzamiento cuenta en el presupuesto.
> - **Sin muestra real:** si una sesión cortada por la cuota deja otra forma, el motivo será `sin-salida`
>   y gastará intento; basta con ajustar `quota.py` con esa muestra.
> - **En `menairos-prueba`:** nada que volver a fijar (ningún fino ni entrada de un workflow reutilizable
>   cambia). Quien quiera la política nueva fija los finos al squash de T-16; la pausa sigue puesta.
> - **Código crítico:** T-16 toca el publicador (`publisher.py`), aunque no es crítica; lo dice el PR.

**T-13 · Pendiente**

> - **Para la 2.ª parte:**
>   - **Workflows:** `repasar.yml` y el fino `repaso`, con el cron de `repaso_horas`.
>   - **Entradas:** `modelo` y `esfuerzo` en `preparar` y `preparar-revision`; `relanzar` y el
>     escalón de `corregir` en `fusionar.yml`, con el intento ≥ 1.
>   - **Con `schedule`:** la rama por defecto.
>   - **Resto:** el manual y las pruebas reales.
> - **Para T-18:** el job que llama a `cerrar` con la salida `cierres` de `menairos repaso` y escribe
>   la marca de lanzamiento `cerrar`, desde el repaso y desde su evento; la recuperación de `revisar`
>   en el PR de cierre. (El hito 1 de `menairos-prueba` ya se cerró con el PR #12: ver la 2.ª parte.)
> - **Fuera de T-13:** `escalado.fallos_seguidos` y `escalado.rondas_pr` de `menairos.toml` no se
>   leen (`attempts.ATTEMPTS` y `pr_rounds.ROUNDS` son constantes). Cambiarlos no tiene efecto y nada
>   avisa.
> - **Límite:** el «otro enfoque» solo llega a `implementar`, y a `corregir` y `revisar` solo el
>   modelo (P5).

**T-13 · Pendiente**

> - **En `menairos-prueba`, tras la fusión:** un **PR de Pedro** que fija los finos al squash y devuelve
>   `recordatorio_horas` a 24 y `repaso_horas` a 3. `repaso` queda activo con la pausa hasta ver una
>   ejecución programada.
> - **Para T-18:** el hito 1 de `menairos-prueba` no relanzará `cerrar`, porque ya tiene su PR de
>   cierre (#12).
> - **Para T-20:** comprobar `schedule` en el repo de la demo (`abiertas.md`).

**T-15 · Pendiente**

> - **Para T-18:** el informe lee cada comentario `metricas` de los issues de las tareas y del
>   seguimiento con `app_comments.read_metrics` (duración, turnos, tokens, disparos y denegaciones),
>   los avisos `presupuesto-aviso` y `presupuesto` del seguimiento y evalúa el hito con
>   `guardrails.milestone`. `cerrar` no tiene topes en `session_settings.limits`: sin ellos no hay
>   disparos de turnos ni de tiempo en sus sesiones.
> - **Límites:** un tope de tiempo que salta no deja `execution_file` (queda «sin dato»); el anti-bucle
>   no se registra (sus notas están donde la sesión escribe); revisar y corregir no avisan del 80 % del
>   día, sino la siguiente evaluación con tarea que lanzar.
> - **Sin tarea:** tampoco veo lector de `modo.resumen_aprendizaje`, `revisores.segunda_opinion_critica`
>   ni `modulos.auto_merge`.
> - **`menairos-prueba`:** no se ha tocado; sus finos no ven estos cambios hasta refijarlos al squash.

**T-17 · Pendiente**

> - **Para T-20:** la nota de versión de v3.1.0 avisa de que E15 cubre también las paradas: un informe
>   anterior con una parada `abierto` pone en rojo `spec validar` (y la N3) al actualizar la CLI.
> - **Sin probar:** que el revisor redacte las paradas como preguntas; lo probará el siguiente
>   `/validar-spec`. Si no lo hace, se le pide una vez más, como con cualquier fallo de formato.

**T-18 · Pendiente**

> - **Para la 2.ª parte:** `preparar-cierre.yml`, `sesion.yml` con `cerrar` y el `corregir` del cierre, el
>   fino `cerrar` (evento, `pull_request_review` → `workflow_dispatch`), los jobs del repaso (y su
>   `seguimiento` con los avisos del PR de cierre), la skill, el manual, la tabla de §1.5 y las pruebas
>   reales en `menairos-prueba`.
> - **Para T-19:**
>   - siete lectores buscan la tarea en `hito-N.tareas.yaml` (`task_context`, `pr_policy`, `pr_merge`,
>     `session_review`, `publisher`, `synchronization` y `milestone_status`): tienen que leer también
>     `correccion.tareas.yaml`;
>   - el formato del registro, las marcas y los ajustes (`closing_checks`, `closing_marks` y
>     `closing_adjustments`), y `change_problems` para comprobar `menairos.toml`;
>   - leer en el PR de cierre de Actions las ✅ marcadas «al siguiente hito» y juzgadas por Pedro sin C03.
> - **Límite:** dos «Request changes» seguidos sobre la misma cabeza dan un segundo `corregir` que no es
>   avance rápido; una ✅ que necesita red falla en el sandbox.

**T-18 · Pendiente**

> - **Pedro:** tras la fusión, un PR de finos de `menairos-prueba` fijado al squash.
> - **Para T-19:**
>   - el #78 abierto, con `V1` en `falla`, el N.1 `T-11` y `aprobado-pedro`;
>   - `preparar-revision` da el intento de `GITHUB_RUN_ATTEMPT`, y no el del repaso, así que las
>     métricas de un `revisar` recuperado dicen «intento 1» con la marca en el 2 (es de T-13; el
>     recuento va por ejecuciones, así que solo afecta a la etiqueta).
> - **Límite:** el primer límite de la 1.ª parte cambia con D17: un segundo dispatch espera al primero
>   y, con la cabeza ya movida, no pasa la puerta.

**T-19 · Pendiente**

> - **Para la 2.ª parte:** el intento de `preparar-revision`, la skill, el manual y la prueba real.
> - **Las claves sin efecto** siguen avisando (P13); `modo_observacion` no se usa para el piloto.

**T-19 · Pendiente**

> - **Pedro:** tras la fusión, un PR de finos de `menairos-prueba` fijado al squash.
> - **Para T-20** (del informe del revisor del #78, que leyó Pedro):
>   - el cierre no avisa si la versión del paquete (`__version__`) no cuadra con la del informe;
>   - la tarea del N.1 solo enlaza `#validación-funcional` y su criterio es que pase la comprobación:
>     no cita la sección ni los criterios de la tarea original, así que un test cualquiera bastaría.
> - **Límite:** un `revisar` lanzado por el evento del PR numera con `GITHUB_RUN_ATTEMPT`, aunque el
>   repaso haya relanzado antes uno de otra cabeza con un intento mayor (solo es la etiqueta).

**T-20 · Pendiente**

> - **Pedro:** tras fusionar T-20, un PR de finos de la demo fijado al squash (`d92ca53` vive en la
>   rama); lo mismo para `menairos-prueba`. Después, `/cerrar-hito 1` y su `--aprobar` en manual.
> - **Preguntas nuevas en `abiertas.md`:** topes a la baja con 5 sesiones, versión del paquete, enlace
>   de la tarea del N.1, el permiso `Actions` en `--comprobar` y quién escribe las Métricas del PR.
> - **Límite:** `d92ca53` no está en la historia de `main`: la demo lo usa con aviso hasta que se
>   vuelva a fijar.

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

## Lecciones del método

Cambia «Ninguna.» por una lista, con un elemento `- …` por lección sobre Menairos: `menairos cierre --aprobar` abre un issue por cada una en el repo de Menairos.

- decisiones validar no detecta un # sin comillas que YAML toma por comentario y corta el texto (17 líneas en 11 ficheros del H1 y 1 en el H0)
