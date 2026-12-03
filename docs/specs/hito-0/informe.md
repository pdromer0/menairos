# Informe del hito 0

<!-- Lo genera `menairos informe 0`. Marca tus veredictos aquí mismo (6.2); `menairos cierre --aprobar` los lee. -->

Cambia `Versión: pendiente` por la versión que se publica (`X.Y.Z`): la etiqueta y la Release serán `vX.Y.Z`.

Versión: pendiente

## Decisiones marcadas

389 decisiones en el hito (278 de Pedro, 111 del agente); 58 marcadas, difíciles de revertir o de impacto alto.

Cambia cada `Veredicto: pendiente` por `aceptada`, `corregir` o `elevar-a-adr`.

### T-05-D1

- Tarea: T-05 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Los esquemas viven en src/menairos/esquemas/ y se leen con importlib.resources
>
> **Motivo:** La CLI se instala con uv tool install y solo se empaqueta src/menairos/; comprobado con el wheel
>
> **Alternativas:**
> - Una carpeta esquemas/ en la raíz del repo (hito-0.md 1.3 hasta T-05)

Veredicto: pendiente

### T-05-D2

- Tarea: T-05 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** jsonschema y PyYAML son dependencias del paquete, con una carga segura de YAML
>
> **Motivo:** La CLI instalada valida en todos los entornos; YAML solo con constructores seguros
>
> **Alternativas:**
> - Dependencias solo de desarrollo
> - Un validador propio sin dependencias

Veredicto: pendiente

### T-05-D6

- Tarea: T-05 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** modulos.revisor_plan es activo por defecto; la tabla de hito-0.md 2.2 se corrige
>
> **Motivo:** Es el valor de diseno.md 3.1 y de hito-0.md 5.7
>
> **Alternativas:**
> - inactivo, como decía la tabla de 2.2, corrigiendo diseno.md 3.1

Veredicto: pendiente

### T-05-D7

- Tarea: T-05 · Decidida por: pedro · Reversibilidad: dificil · Impacto: bajo

> **Decisión:** El ancla de especificacion es opcional (fichero.md o fichero.md#ancla)
>
> **Motivo:** Los casos límite de hito-0.md 2.3 dicen que un enlace sin ancla vale y apunta al fichero entero
>
> **Alternativas:**
> - Ancla obligatoria, quitando ese caso límite de 2.3

Veredicto: pendiente

### T-07-D1

- Tarea: T-07 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El envoltorio rechaza todo DELETE salvo quitar una relación «blocked by» entre issues: una lista explícita con un único patrón de ruta (fullmatch, sin consulta), comprobada antes de llamar a gh
>
> **Motivo:** Quitar una dependencia borra un enlace, no datos, y spec publicar la necesita (tabla de idempotencia de 2.4)
>
> **Alternativas:**
> - Ningún DELETE, y que spec publicar solo avise de las dependencias quitadas
> - Permitir DELETE en cualquier ruta de dependencias

Veredicto: pendiente

### T-08-D1

- Tarea: T-08 · Decidida por: pedro · Reversibilidad: dificil · Impacto: alto

> **Decisión:** La marca oculta lleva una huella de tres partes, huella=<título>.<cuerpo>.<etiquetas>, cada una con los 16 primeros hex del SHA-256 del título, del cuerpo generado sin la marca y de las etiquetas que pone publicar; se compara entera para saber si la tarea cambió y por partes para saber qué cambió (P1)
>
> **Motivo:** Con una sola huella no se puede saber si el cuerpo actual era el generado (haría falta el título y las etiquetas de antes) ni qué modo:* puso publicar
>
> **Alternativas:**
> - Una sola huella, con etiquetas=… en claro en la marca, sin detectar el cuerpo editado a mano

Veredicto: pendiente

### T-08-D2

- Tarea: T-08 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Misma huella, el issue no se toca aunque se haya editado a mano; huella distinta y abierto, se relee el issue y se reescribe solo la parte que cambió (título, cuerpo o etiquetas), con la marca nueva dentro del cuerpo actual si su parte no cambió; huella distinta y cerrado, solo un aviso (decisión 1 y P2)
>
> **Motivo:** No deshacer lo que Pedro edita a mano ni un en-curso puesto mientras se publica
>
> **Alternativas:**
> - Reescribir título, cuerpo y etiquetas cada vez que cambie la huella
> - Escribir sobre la lectura del principio de la ejecución

Veredicto: pendiente

### T-08-D3

- Tarea: T-08 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Las dependencias se sincronizan en cada ejecución, cambie o no la huella, solo entre issues con una marca del hito (también los de tareas borradas) y solo en issues abiertos; se gestionan solo en el YAML, así que una relación a mano entre dos issues del hito se quita (P3 y el añadido de Pedro)
>
> **Motivo:** Es lo único que completa un fallo entre crear los issues y crear las dependencias
>
> **Alternativas:**
> - Sincronizarlas solo cuando cambia la huella

Veredicto: pendiente

### T-08-D13

- Tarea: T-08 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Ninguna escritura en GitHub fuera de menairos-prueba salvo el push de la rama y el PR; contra pdromer0/menairos, solo --seco (decisión 2 del encargo)
>
> **Motivo:** La publicación del hito 0 la hace Pedro después de fusionar
>
> **Alternativas:**
> - Publicar el hito 0 desde la tarea

Veredicto: pendiente

### T-08-D22

- Tarea: T-08 · Decidida por: pedro · Reversibilidad: dificil · Impacto: alto

> **Decisión:** El cuerpo nombra las dependencias solo por id, separadas por comas («Depende de: T-02, T-03»), y render deja de recibir las demás tareas; sustituye a la parte de las dependencias de T-08-D9
>
> **Motivo:** Con los títulos, renombrar una tarea cambiaba la huella del cuerpo de todas las que dependen de ella, y sus cuerpos se reescribían perdiendo las casillas marcadas; la relación «blocked by» ya enseña los títulos
>
> **Alternativas:**
> - Mantener «T-xx · título» y aceptar la reescritura al renombrar

Veredicto: pendiente

### T-08-D23

- Tarea: T-08 · Decidida por: pedro · Reversibilidad: dificil · Impacto: alto

> **Decisión:** La marca lleva el modo en claro entre hito= y huella= (<!-- menairos:tarea=T-03 hito=0 modo=didactico huella=… -->), sin modo= si no hay ninguno; tipo:tarea, critica y area:* son siempre de publicar y el modo:* de publicar es el de la marca. Un modo= desconocido, vacío, repetido o detrás de huella= hace ilegible la marca entera, y el modo no se lee sin la huella. Sustituye a la deducción por candidatos de T-08-D10
>
> **Motivo:** La deducción por candidatos fallaba si el área vieja ya no estaba ni en el YAML ni en el issue, y el modo de publicar pasaba a contar como puesto a mano
>
> **Alternativas:**
> - Seguir deduciendo las etiquetas de antes con candidatos

Veredicto: pendiente

### T-09-D1

- Tarea: T-09 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Las plantillas de documentos viven en src/menairos/plantillas/docs/, dentro del paquete, y se leen con importlib.resources; un test comprueba que viajan en el wheel. También las de stack (src/menairos/plantillas/stacks/, P3)
>
> **Motivo:** uv tool install solo instala el paquete; una carpeta plantillas/ en la raíz no llegaría a la CLI
>
> **Alternativas:**
> - Una carpeta plantillas/ en la raíz, copiada al paquete al construir el wheel

Veredicto: pendiente

### T-09-D2

- Tarea: T-09 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Manda el cuerpo que genera spec publicar, que no cambia: la plantilla de issue «Tarea» pasa a tener sus secciones (Especificación, Criterios de aceptación y Datos, con las mismas etiquetas), sin la marca; un test compara las dos
>
> **Motivo:** Cambiar el texto fijo del cuerpo cambiaría la huella de todas las tareas, y la publicación siguiente reescribiría los cuerpos abiertos y perdería sus casillas marcadas
>
> **Alternativas:**
> - Cambiar el cuerpo generado para que se pareciera a la plantilla antigua

Veredicto: pendiente

### T-10-D1

- Tarea: T-10 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La plantilla python-uv sale de los ficheros probados de Menairos, y Menairos adopta los scripts compuestos (n1, n2 y n3 de base, y las partes de scripts/stack/python-uv/). Un test compara base + python-uv con el menairos.toml del repo contra sus scripts, su CI y sus hooks, y solo admite dos diferencias declaradas: spec validar en la N3 y el exclude de check-yaml (P1)
>
> **Motivo:** Con los scripts de antes, la lista de diferencias sería tan larga que el test dejaría de vigilar; Menairos se come su propia comida
>
> **Alternativas:**
> - Mantener los scripts de Menairos y declarar todas las diferencias de estructura

Veredicto: pendiente

### T-10-D3

- Tarea: T-10 · Decidida por: pedro · Reversibilidad: dificil · Impacto: alto

> **Decisión:** El contrato común sirve para varias tecnologías: cada plantilla de lenguaje declara lo suyo en [propiedad] (extensiones y carpetas; gana la extensión), los scripts del proyecto ejecutan la parte de cada plantilla presente, todas aunque falle una, y salen con 0 o 1. Las órdenes del proyecto (n1, n2 y n3) son de base; desaparece extensiones_formato. Dos plantillas de juguete, solo en tests/data/stacks/, prueban la composición
>
> **Motivo:** Es lo que pidió Pedro para que el contrato no haya que rehacerlo con el segundo lenguaje
>
> **Alternativas:**
> - Un contrato solo para Python, que se generaliza cuando llegue otro lenguaje

Veredicto: pendiente

### T-10-D10

- Tarea: T-10 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Las rutas de scripts/n1.sh son rutas de tests, y una sin dueña es un error; los ficheros tocados solo sirven, por la API (Contract.templates_for), para elegir plantilla, y uno sin dueña se ignora (P8)
>
> **Motivo:** Deducir en bash qué tests cubren un fichero tocado sería adivinar
>
> **Alternativas:**
> - Que las rutas de n1 sean ficheros tocados

Veredicto: pendiente

### T-11-D3

- Tarea: T-11 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El primer commit de un repo nuevo lleva todo lo que no ignora el .gitignore (git add -A), y la salida lista lo que no es de las plantillas. Con conflictos no hay commit, ni uv sync, ni pre-commit install: la capa para en el primer paso que no queda en ok o hecho (P3)
>
> **Motivo:** menairos.toml y los docs de /crear-spec tienen que entrar en el primer commit; con conflictos, el repo no está completo y cualquier paso posterior trabajaría sobre ficheros a medias
>
> **Alternativas:**
> - Añadir solo lo compuesto, uv.lock y menairos.toml

Veredicto: pendiente

### T-12-D2

- Tarea: T-12 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El repo se crea con POST /user/repos por menairos.github, y después git remote add y git push de main con la credencial de gh; sin gh repo create ni excepción al ADR 0016 (P2)
>
> **Motivo:** gh repo create usa GraphQL, y esos dos git ya hacían falta para completar un fallo a mitad
>
> **Alternativas:**
> - gh repo create --source --push, con una excepción anotada en el ADR 0016

Veredicto: pendiente

### T-12-D5

- Tarea: T-12 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Un ruleset Proteger main distinto es manual, con sus diferencias, y nunca se reescribe. Un check de más es un aviso; una regla desconocida o repetida, otra excepción o un ci ligado a una app son diferencias (P5)
>
> **Motivo:** Un PUT borraría lo que Pedro añadió, y una regla de más no siempre hace más estricta la protección
>
> **Alternativas:**
> - Reescribirlo con PUT

Veredicto: pendiente

### T-12-D13

- Tarea: T-12 · Decidida por: pedro · Reversibilidad: dificil · Impacto: alto

> **Decisión:** Crear el repo y el primer push solo los hace menairos entorno github; sin nombrar la capa salen como manual, con los commits y ficheros que se publicarían (P13)
>
> **Motivo:** Si no, una sola orden haría git add -A, el primer commit y la publicación, y la CLI no puede borrar lo publicado
>
> **Alternativas:**
> - Parar solo si el primer commit es de esa misma ejecución
> - No parar

Veredicto: pendiente

### T-16-D17

- Tarea: T-16 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Las claves en la historia no dependen solo de la skill: `spec fase cerrar 6` no cierra con `proyecto.visibilidad = "publico"` si el estado dice `mvp.secretos = con_hallazgos`, y `entorno github` no crea ni publica un repo público en ese caso (paso `error`, sin escribir nada en GitHub) (ajuste de la revisión)
>
> **Motivo:** Lo que se borró después de un commit se publica con el repo y publicar no se deshace; una regla que solo está en el texto de una skill se salta con solo no seguirla
>
> **Alternativas:**
> - Dejarlo en la skill, como en el plan aprobado (D5)
> - Un aviso en `spec validar`

Veredicto: pendiente

### T-16-D21

- Tarea: T-16 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Una clave que pueda estar oculta por un `.gitleaksignore` o un `.gitleaks.toml` del MVP, o un clon superficial, da `mvp.secretos = "no_comprobado"` y no `"limpio"` (segunda ronda de ajustes)
>
> **Motivo:** El resultado de un escaneo que algo puede esconder no prueba que la historia esté limpia; con `limpio` pasaban las dos negativas de D17 y se publicaba la clave
>
> **Alternativas:**
> - Solo un aviso, que es como estaba
> - Escanear ignorando los ficheros del MVP, con una configuración propia

Veredicto: pendiente

### T-16-D22

- Tarea: T-16 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** `no_comprobado` bloquea lo público igual que `con_hallazgos` (fase 6 y `entorno github`): para publicar en abierto hace falta `limpio`. Vale también para `--sin-secretos`, que dejaba de ser «solo si será privado» sin que nadie lo hiciera cumplir (segunda ronda de ajustes)
>
> **Motivo:** Publicar no se deshace; una historia sin comprobar puede tener claves. Antes solo bloqueaba `con_hallazgos`
>
> **Alternativas:**
> - Bloquear solo `con_hallazgos`, como en D17

Veredicto: pendiente

### T-17-D5

- Tarea: T-17 · Decidida por: pedro · Reversibilidad: dificil · Impacto: bajo

> **Decisión:** El hito que se especifica va en la clave `hito_actual` del estado, junto a `fase_actual`; sin ella, el hito 1 (P5)
>
> **Motivo:** TOML no admite `hito = 2` junto a las subtablas `[hito.N]` (`Cannot overwrite a value`)
>
> **Alternativas:**
> - Tabla `[hito]` con `actual = 2` mezclada con las subtablas

Veredicto: pendiente

### T-18-D5

- Tarea: T-18 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** `spec aprobar` anota `[hito.N] aprobado` en el estado y `spec publicar` añade `publicado`, sin hacer commits. Reabrir una fase anula la aprobación de lo no publicado. Sin estado no hay marca y publicar no depende de ella; los A05 no impiden aprobar y no hay huella de los documentos (P3)
>
> **Motivo:** Es la marca que T-15 dejó para esta tarea. Una CLI anterior no lee un estado con `[hito.N]`
>
> **Alternativas:**
> - Una huella de los documentos revisados
> - Que publicar exija la aprobación

Veredicto: pendiente

### T-18-D7

- Tarea: T-18 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Un E15 por bloqueante abierto, y también si el informe no se puede leer entero; sin informe no hay E15. El cierre de la fase 8 no lo cuenta y la skill sigue si en la capa 1 solo hay E15 (P5)
>
> **Motivo:** Lo que no se puede leer no demuestra que no quede ninguno abierto, y sin la excepción no se podría volver a `/crear-spec`
>
> **Alternativas:**
> - Dejar pasar un informe ilegible con un aviso

Veredicto: pendiente

### T-19-D1

- Tarea: T-19 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Un solo filtro: pasan el dueño de proyecto.repo (type User) y menairos-agente[bot] (type Bot), con el login entero, sin distinguir mayúsculas y en ASCII. De los comentarios ignorados solo sale cuántos son
>
> **Motivo:** El texto de cualquiera podría dar instrucciones al modelo (punto 18, ADR 0014). El login es único en GitHub, y el tipo distingue a una persona de una App
>
> **Alternativas:**
> - Mirar author_association
> - Pasar los comentarios ajenos marcados como no fiables

Veredicto: pendiente

### T-19-D2

- Tarea: T-19 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El mismo filtro se aplica al autor del issue: si es de otra persona, la orden para (issue-ajeno) sin leer nada más y sin pasar su título ni su cuerpo (P1)
>
> **Motivo:** El cuerpo y el título de un issue ajeno son el mismo riesgo que sus comentarios, y el ADR 0014 dice que los issues son solo de Pedro y de la App
>
> **Alternativas:**
> - Avisar y pasar el cuerpo

Veredicto: pendiente

### T-19-D10

- Tarea: T-19 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El filtro acepta ya a menairos-agente[bot], aunque la App aún no aparece en la API; Pedro la registra ahora para reservar el nombre, y T-26 añade al filtro la comprobación de su id (P8)
>
> **Motivo:** El login y el tipo no distinguen a la App de Pedro de otra que tomara ese nombre; su id sí, pero no se conoce hasta que la App exista
>
> **Alternativas:**
> - No aceptar a la App hasta T-26

Veredicto: pendiente

### T-20-D2

- Tarea: T-20 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El anti-bucle también se registra en PostToolUseFailure, y §5.5 y diseno.md se corrigen (P1)
>
> **Motivo:** PostToolUse solo se ejecuta si la herramienta tuvo éxito; un Bash que falla va a PostToolUseFailure con «Exit code N» en error. Verificado en la documentación y en la prueba real. Sin esto, el anti-bucle no vería ningún fallo
>
> **Alternativas:**
> - Dejar solo PostToolUse, como decía §5.5

Veredicto: pendiente

### T-20-D3

- Tarea: T-20 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Sin la CLI en el PATH ningún hook bloquea: plugin/hooks/run.sh, en bash y sin jq, sale con 0, y session-start avisa una vez por proyecto (marca en .cache/menairos/aviso-sin-cli) con «uv tool install git+https://github.com/pdromer0/menairos» (P2, decisión A de Pedro)
>
> **Motivo:** Un hook que falla porque falta un programa no debe romper una sesión; el aviso único dice cómo arreglarlo sin repetirse
>
> **Alternativas:**
> - Llamar a menairos directamente desde hooks.json, sin puente (un 127 no bloquea, pero deja un error en cada hook)
> - Un script en Python (necesitaría un intérprete que tampoco está garantizado)

Veredicto: pendiente

### T-20-D7

- Tarea: T-20 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La huella del árbol es git status --porcelain, git diff HEAD y el contenido de los ficheros nuevos, sin .cache/menairos/ (P6)
>
> **Motivo:** git diff no enseña los ficheros sin seguimiento: editar uno nuevo no cambiaría la huella y se bloquearía de más. Sin excluir el registro, un proyecto que no ignore .cache nunca bloquearía
>
> **Alternativas:**
> - git status y git diff, como decía 5.5
> - El árbol de un índice temporal, como scripts/n2.sh

Veredicto: pendiente

### T-20-D8

- Tarea: T-20 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Todos los hooks son no-op sin menairos.toml en la raíz; un error interno sale con 1 (no bloquea) y el único bloqueo deliberado es el deny del anti-bucle y el block de stop
>
> **Motivo:** Un hook instalado en un proyecto que no es de Menairos o con un fallo propio no puede romper la sesión
>
> **Alternativas:**
> - Salir con 2 ante un error interno (bloquearía la herramienta)

Veredicto: pendiente

### T-22-D1

- Tarea: T-22 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El PR de T-22 lleva Refs #30 y #30 sigue abierto hasta cumplir todos sus criterios. La prueba en la nube se hace con T-24 y la didáctica, con T-13. T-23 va después de cerrar #30 (P1)
>
> **Motivo:** T-23 depende de T-22: con #30 abierto, menairos contexto la para. T-24 no depende de ella
>
> **Alternativas:**
> - Cerrar #30 tras T-13 y hacer la prueba en la nube con T-23
> - Quitar la dependencia de T-23 en el YAML

Veredicto: pendiente

### T-22-D3

- Tarea: T-22 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Cada papel de [modelos] acepta un modelo o una tabla con modelo y esfuerzo. Por defecto, las tareas críticas y las delicadas usan Opus high; el resto, Sonnet high (encargo)
>
> **Motivo:** El esfuerzo importa tanto como el modelo, y admitir las dos formas no rompe ningún menairos.toml
>
> **Alternativas:**
> - Claves aparte para el esfuerzo
> - Solo la tabla

Veredicto: pendiente

### T-22-D7

- Tarea: T-22 · Decidida por: pedro · Reversibilidad: dificil · Impacto: bajo

> **Decisión:** Las tareas aceptan complejidad normal o delicada (por defecto, normal). No entra en el issue ni en su huella: añadirla a tareas publicadas no reescribe nada (encargo)
>
> **Motivo:** Reescribir el cuerpo de un issue borra sus casillas marcadas
>
> **Alternativas:**
> - Una etiqueta en el issue
> - Incluirla en la huella

Veredicto: pendiente

### T-22-D11

- Tarea: T-22 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El issue se lee solo con menairos contexto. De los PR, solo el propio, con dos órdenes fijas. La skill no lee comentarios de PR: los ajustes los da Pedro en la sesión (P8 y criba)
>
> **Motivo:** Cualquiera puede escribir en un repo público, y la nube trae herramientas que se saltan el filtro. Sin el dueño en head, GitHub da los PR de cualquiera (probado)
>
> **Alternativas:**
> - Prohibir solo gh
> - Una orden de la CLI que filtre los comentarios del PR

Veredicto: pendiente

### T-22-D16

- Tarea: T-22 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** plugin.json no lleva version hasta la 3.0.0; la vuelve a fijar T-28 (encargo)
>
> **Motivo:** Con una versión fija, los commits nuevos no llegan a quien ya tiene el plugin instalado
>
> **Alternativas:**
> - Subir la versión en cada cambio

Veredicto: pendiente

### T-23-D1

- Tarea: T-23 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El envoltorio de GitHub permite un segundo DELETE: quitar la etiqueta «en-curso» de un issue (DELETE repos/DUEÑO/REPO/issues/N/labels/en-curso, con fullmatch, sin consulta y sin otro nombre de etiqueta). Es la segunda excepción, como la de «blocked by» de T-07. La regla de .claude/settings.json que prohíbe gh api DELETE al agente y AGENTS.md no cambian
>
> **Motivo:** Quitar una marca no borra datos, y 5.6 pide que sincronizar la quite. El agente sigue sin poder lanzar un DELETE por su cuenta: solo lo hace la CLI, con un patrón exacto y su test
>
> **Alternativas:**
> - Que Pedro quite la etiqueta a mano tras cada fusión
> - Un PATCH de las etiquetas del issue (reescribe todas y puede pisar un cambio hecho a la vez)

Veredicto: pendiente

### T-23-D2

- Tarea: T-23 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Un PR solo cuenta como fusionado si GET pulls/N da merged igual a true (el listado de PR no trae merged), su autor es de confianza, su base es main y su rama es de este repo. Si no, la orden para con un error y no toca nada: ni git ni GitHub
>
> **Motivo:** 5.6 prohíbe dar un PR por fusionado sin esa comprobación. state o merged_at no bastan (un PR cerrado sin fusionar tiene state closed), y el texto y la rama de un PR ajeno no se usan
>
> **Alternativas:**
> - Decidir por state o por merged_at del listado
> - Fiarse del número del PR sin leer su autor ni su rama

Veredicto: pendiente

### T-23-D3

- Tarea: T-23 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** «Todos sus commits entraron» es que el último commit de la rama local sea ascendiente del head.sha del PR (git merge-base --is-ancestor). Si falta ese commit en local, se pide refs/pull/N/head. Se borra con git branch -D solo tras esa comprobación, y el mensaje da el comando para recuperarla. La rama remota no se toca
>
> **Motivo:** Pedro fusiona por squash: la rama nunca es ascendiente de main y git branch -d siempre se negaría. El head del PR es lo que se fusionó
>
> **Alternativas:**
> - Comparar con origin/main (nunca da que entró)
> - Comparar el árbol con el de main tras el squash
> - No borrar nunca la rama

Veredicto: pendiente

### T-24-D3

- Tarea: T-24 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** El formato del informe es fijo y es el contrato con «cierre --aprobar» (T-25): cada decisión marcada es un «### T-05-D1» seguido de una línea «Veredicto: pendiente»; cada comprobación es un elemento «- [ ]», marcado con «[x]» si funciona y con «[!]» y «fallo: …» si no
>
> **Motivo:** T-25 lee lo que Pedro marca: si el formato se mueve después, cada informe antiguo deja de leerse. Fijarlo ahora, con lo que ya se imprime, es lo barato
>
> **Alternativas:**
> - Un YAML o un JSON aparte para los veredictos
> - Un formato libre que T-25 interprete

Veredicto: pendiente

### T-24-D4

- Tarea: T-24 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Nada libre de GitHub llega al informe. Los PR solo cuentan si su autor pasa is_trusted y su rama es de este repo; los enlaces los construye la CLI; la hora del plan debe ser un UTC estricto y la duración de la N3 una línea corta de letras, cifras y «. , : ~ ( ) + -», o salen «ilegible». Lo que escribe otra persona en el repo (decisiones, anexo) va citado
>
> **Motivo:** El informe lo leen Pedro y T-25, y lo que se cuela como un encabezado o una línea «Veredicto:» cambiaría lo que se cierra (lección de T-19: un solo filtro para lo ajeno)
>
> **Alternativas:**
> - Copiar el cuerpo de los PR y confiar en su autor
> - Escapar el Markdown en vez de citarlo

Veredicto: pendiente

### T-24-D5

- Tarea: T-24 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Las órdenes de las ✅ se trocean con shlex, sin shell, y se ejecutan con System.run en la raíz del proyecto y con 600 s de tope. Pasa si sale con 0; si no, queda «[ ]» con una nota (código, 127, 124 u orden inválida). De la salida de la orden solo se guarda su código
>
> **Motivo:** Las órdenes vienen de hito-N.md, que escribe una persona: sin shell, un «;» o un «&&» no lanza un segundo programa. La salida no entra para no copiar logs al informe
>
> **Alternativas:**
> - Ejecutarlas con shell, para admitir tuberías
> - Copiar las últimas líneas de la salida de las que fallan

Veredicto: pendiente

### T-25-D1

- Tarea: T-25 · Decidida por: pedro · Reversibilidad: dificil · Impacto: alto

> **Decisión:** La versión sale de la línea «Versión: X.Y.Z» del informe (P1). Se genera como «pendiente» y la cambia Pedro. Vale con «v» delante, sin prerelease ni ceros delante, y la etiqueta es vX.Y.Z
>
> **Motivo:** La decide Pedro con sus otras marcas, queda en el PR, es la misma al repetir y vale para cualquier stack. No cambia la firma de 6.3 ni un esquema
>
> **Alternativas:**
> - Una opción --version en la orden
> - Una clave proyecto.version en menairos.toml
> - La versión del manifiesto del stack
> - Calcularla con el número del hito

Veredicto: pendiente

### T-25-D2

- Tarea: T-25 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La regla ask es Bash(*menairos cierre *--aprobar*), en la plantilla base y en el .claude/settings.json de este repo (P2)
>
> **Motivo:** La anterior no cubría «uv run», que python-uv permite, ni --json ni otro orden. ask gana a allow, pero no es una frontera de seguridad, y la especificación lo dice
>
> **Alternativas:**
> - Una regla por cada forma de lanzarla, que deja fuera la ruta completa

Veredicto: pendiente

### T-25-D3

- Tarea: T-25 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Se prohíben las fusiones con gh api (pulls/N/merge, merge-async y repos/…/merges) en la plantilla y en este repo, y el cliente de GitHub rechaza toda fusión salvo, con allow_merge, un squash de un PR con su commit (P3)
>
> **Motivo:** Solo estaba prohibido gh pr merge: por REST se podía fusionar. La barrera del cliente cubre la CLI y el deny cubre las órdenes del agente
>
> **Alternativas:**
> - Solo la barrera del cliente, que no frena un gh api a mano

Veredicto: pendiente

### T-25-D4

- Tarea: T-25 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Si la etiqueta existe en otro commit, existe con el PR aún abierto, o la fusión ya tiene otra vX.Y.Z, la orden para antes de escribir (P4)
>
> **Motivo:** Seguir, como decía 6.7, publicaría una Release de otro código o dos versiones del mismo
>
> **Alternativas:**
> - Seguir con un aviso

Veredicto: pendiente

### T-25-D5

- Tarea: T-25 · Decidida por: pedro · Reversibilidad: dificil · Impacto: bajo

> **Decisión:** Las lecciones sobre el método salen de una sexta sección del informe, «Lecciones del método», que Pedro escribe como una lista. Cada una abre un issue en pdromer0/menairos (P5)
>
> **Motivo:** 6.3 pide abrir esos issues y no decía de dónde salen. lecciones.md abriría uno por cada regla
>
> **Alternativas:**
> - Que el paso no haga nada en el H0
> - Leer docs/proceso/lecciones.md

Veredicto: pendiente

### T-25-D7

- Tarea: T-25 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Entre los pasos 5 y 6 la orden hace el commit y el push de los YAML, los ADR y su índice a la rama del PR, y espera a los checks hasta 20 minutos (P7)
>
> **Motivo:** main está protegida: o esos ficheros van en el PR o se quedan fuera. ADR 0012 pide un solo comando
>
> **Alternativas:**
> - Parar después del push y que Pedro la repita siempre

Veredicto: pendiente

### T-25-D9

- Tarea: T-25 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Una sola confirmación de cierre --aprobar cubre todas sus escrituras, si antes --seco enseña el método, la ruta y el cuerpo de cada una (P10)
>
> **Motivo:** 6.3 es un solo comando, y la regla ask confirma la orden entera
>
> **Alternativas:**
> - Preguntar en la CLI antes de cada escritura

Veredicto: pendiente

### T-25-D11

- Tarea: T-25 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Todo se lee de un commit (la cabeza del PR, u origin/main si ya está fusionado). HEAD solo puede ir por delante con un único commit que tenga exactamente los ficheros calculados. No hay más defensas ante ediciones a la vez (P12)
>
> **Motivo:** Sin eso, la orden subiría y fusionaría commits locales que Pedro no vio en el PR (hallazgo bloqueante de revisor-plan)
>
> **Alternativas:**
> - Leer del disco y admitir cualquier commit por delante
> - Comparar solo los nombres de los ficheros

Veredicto: pendiente

### T-25-D12

- Tarea: T-25 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La orden exige ci en success y los demás checks exigidos (que admiten skipped y neutral) en el commit que fusiona, y la rama al día, sin fiarse del ruleset
>
> **Motivo:** Pedro es una excepción del ruleset: la API podría fusionar con el ci en rojo
>
> **Alternativas:**
> - Dejar que GitHub rechace la fusión

Veredicto: pendiente

### T-25-D16

- Tarea: T-25 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** Además de ci y de los checks que exige el ruleset, cierre para si cualquier check run o commit status de la cabeza del PR ha terminado en failure, cancelled, timed_out o action_required, aunque el ruleset no lo exija. Los que sigan en marcha se esperan dentro de los mismos 20 minutos; skipped y neutral valen (P14, decidida durante la prueba real)
>
> **Motivo:** El PR 51 se fusionó con CodeQL en rojo porque el ruleset solo exige ci
>
> **Alternativas:**
> - Mirar solo ci y los checks exigidos, como decía el plan

Veredicto: pendiente

### T-26-D1

- Tarea: T-26 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La App menairos-agente tiene los permisos mínimos del punto 18 y está instalada solo en pdromer0/menairos-prueba. Pedro hace los pasos manuales y el agente no ve ningún secreto
>
> **Motivo:** Es lo que piden las verificaciones y nada más
>
> **Alternativas:**
> - Instalarla en toda la cuenta

Veredicto: pendiente

### T-26-D2

- Tarea: T-26 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** checks, contents, issues y pull_requests en escritura, y metadata en lectura. Ni workflows, ni actions, ni administración (P2)
>
> **Motivo:** Permisos mínimos; lo que falte para el H1 se anota y se decide al especificarlo
>
> **Alternativas:**
> - Añadir actions y variables para el orquestador

Veredicto: pendiente

### T-26-D6

- Tarea: T-26 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** T-26 solo documenta los ids de la App. La comprobación del id en is_trusted, con su test, va en una tarea aparte y la pregunta sigue abierta (P1)
>
> **Motivo:** El encargo limita este repo a documentación
>
> **Alternativas:**
> - Cambiar is_trusted en esta tarea

Veredicto: pendiente

### T-27-D9

- Tarea: T-27 · Decidida por: pedro · Reversibilidad: reversible · Impacto: alto

> **Decisión:** La ✅ de --comprobar sobre menairos-demo, que al acabar el hito sale con 1 por el paso «plantillas» (.gitignore y pyproject.toml cambiados por las tareas), queda anotada como fallo de --comprobar, no de la demo; T-27 no cambia src/ y se propone una tarea de corrección antes de T-28
>
> **Motivo:** No es un fallo de la demo, sino de --comprobar, que confunde un cambio legítimo del proyecto con un conflicto; arreglarlo es código fuera del alcance de T-27
>
> **Alternativas:**
> - Arreglar --comprobar en esta rama
> - Cambiar la orden de la ✅ por una que no dependa de cómo evolucione el proyecto

Veredicto: pendiente

## Validación funcional

El agente ha ejecutado cada ✅: `[x]` es que su orden pasó. Las 👁 son tuyas: marca `[x]` lo que funciona, o cambia `[ ]` por `[!]` y añade `fallo: …` con lo que has visto.

- [ ] 👁 `/crear-spec` en modo lluvia de ideas con una idea pequeña: la conversación es guiada y los documentos salen con el formato de las plantillas.
- [x] ✅ `/validar-spec`: la capa 1 detecta un ciclo de dependencias sembrado a propósito — `uv run pytest tests/demo/test_validar_ciclo.py`
- [ ] 👁 `/validar-spec`: el informe del revisor tiene sentido; con el OK, se publican el milestone, los issues, las dependencias y las etiquetas.
- [x] ✅ `/preparar-entorno`: `--comprobar` en verde sobre `menairos-demo` — `menairos entorno --comprobar --raiz ../menairos-demo`
- [ ] 👁 `/implementar` de una tarea en una sesión en la nube: plan de 8 apartados, PR con anexo y fichero de decisiones.
- [ ] 👁 `/implementar` de otra tarea en local y en modo didáctico: los conceptos se explican antes.
- [x] ✅ `/cerrar-hito` básico: el informe se genera y `--aprobar` cierra, etiqueta y publica la Release — `uv run pytest tests/demo/test_cierre.py`

## Métricas

28 tareas; 26 con PR, de ellos 26 fusionados. PR descartados por su autor o su rama: 0.

| Tarea | PR | Estado | Abierto → fusionado | Plan aprobado | N3 | Rondas | Ajustes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| T-01 | sin PR | — | — | — | — | — | — |
| T-02 | [#1](https://github.com/pdromer0/menairos/pull/1) | fusionado | 2:01:00 | sin dato | sin dato | 0 | no |
| T-03 | [#2](https://github.com/pdromer0/menairos/pull/2) | fusionado | 0:05:04 | sin dato | sin dato | 0 | no |
| T-04 | [#3](https://github.com/pdromer0/menairos/pull/3) | fusionado | 0:31:21 | sin dato | sin dato | 0 | no |
| T-05 | [#4](https://github.com/pdromer0/menairos/pull/4) | fusionado | 0:14:37 | sin dato | 11:12. Apertura del PR: 11:13. | 0 | no |
| T-06 | [#5](https://github.com/pdromer0/menairos/pull/5) | fusionado | 1:02:37 | sin dato | sin dato | 0 | no |
| T-07 | [#6](https://github.com/pdromer0/menairos/pull/6) | fusionado | 1:36:13 | sin dato | sin dato | 0 | no |
| T-08 | [#7](https://github.com/pdromer0/menairos/pull/7) | fusionado | 0:08:29 | sin dato | sin dato | 0 | no |
| T-09 | [#37](https://github.com/pdromer0/menairos/pull/37) | fusionado | 0:02:28 | sin dato | sin dato | 0 | no |
| T-10 | [#38](https://github.com/pdromer0/menairos/pull/38) | fusionado | 0:04:05 | sin dato | sin dato | 0 | no |
| T-11 | [#39](https://github.com/pdromer0/menairos/pull/39) | fusionado | 40:13:09 | sin dato | sin dato | 0 | no |
| T-12 | [#41](https://github.com/pdromer0/menairos/pull/41) | fusionado | 3:38:38 | sin dato | sin dato | 0 | no |
| T-13 | [#45](https://github.com/pdromer0/menairos/pull/45) | fusionado | 0:09:05 | 2026-11-30T10:16:25Z | 1 min 25 s (85 s) | 0 | no |
| T-14 | [#47](https://github.com/pdromer0/menairos/pull/47) | fusionado | 0:05:21 | 2026-11-30T12:27:52Z | 59 s | 0 | no |
| T-15 | [#49](https://github.com/pdromer0/menairos/pull/49) | fusionado | 0:25:45 | 2026-11-30T15:42:06Z | 2 min 8 s | 0 | no |
| T-16 | [#51](https://github.com/pdromer0/menairos/pull/51) | fusionado | 12:52:26 | 2026-11-30T18:09:26Z | ilegible | 0 | sí |
| T-17 | [#56](https://github.com/pdromer0/menairos/pull/56) | fusionado | 0:08:07 | 2026-12-01T19:20:26Z | 1 min 57 s | 0 | no |
| T-18 | [#54](https://github.com/pdromer0/menairos/pull/54) | fusionado | 2:29:53 | 2026-12-01T14:01:09Z | 107 s (la primera, en rojo, 112 s) | 0 | sí |
| T-19 | [#42](https://github.com/pdromer0/menairos/pull/42) | fusionado | 0:16:30 | ilegible | sin dato | 0 | no |
| T-20 | [#43](https://github.com/pdromer0/menairos/pull/43) | fusionado | 0:07:45 | sin dato | sin dato | 0 | no |
| T-21 | [#40](https://github.com/pdromer0/menairos/pull/40) | fusionado | 0:27:42 | sin dato | sin dato | 0 | no |
| T-22 | [#44](https://github.com/pdromer0/menairos/pull/44) | fusionado | 14:27:43 | 2026-11-29T19:03:37Z | 45 s | 0 | no |
| T-23 | [#48](https://github.com/pdromer0/menairos/pull/48) | fusionado | 0:37:21 | 2026-11-30T15:42:22Z | 78 s | 0 | no |
| T-24 | [#46](https://github.com/pdromer0/menairos/pull/46) | fusionado | 2:11:57 | 2026-11-30T11:12:07Z | ilegible | 0 | sí |
| T-25 | [#53](https://github.com/pdromer0/menairos/pull/53) | fusionado | 0:50:04 | 2026-11-30T19:01:04Z | 136 s | 0 | no |
| T-26 | [#55](https://github.com/pdromer0/menairos/pull/55) | fusionado | 0:37:05 | 2026-12-01T14:01:16Z | 141 s | 0 | no |
| T-27 | [#64](https://github.com/pdromer0/menairos/pull/64) | fusionado | 0:03:54 | 2026-12-02T08:32:48Z | 2 min 50 s | 0 | no |
| T-28 | sin PR | — | — | — | — | — | — |

## Desviaciones y pendientes

**T-01 · Diferencias con la documentación**

> - `GET /repos/{o}/{r}/automated-security-fixes` con las actualizaciones desactivadas devolvió
>   `200` con `{"enabled": false, "paused": false}`, no el `404` documentado: `--comprobar` (T-12)
>   debe leer el campo `enabled`.
> - El ruleset aceptó como obligatorio un check (`ci`) que nunca se había ejecutado: no hizo falta
>   el plan B del ajuste 2.
> - El actor `User` funciona en las excepciones de un repo personal: no hizo falta el plan B del
>   ajuste 4.
> - La aprobación de los PR de forks tiene ruta REST a nivel de repo
>   (`/repos/{o}/{r}/actions/permissions/fork-pr-contributor-approval`); la documentación oficial
>   consultada solo mostraba la de organización y empresa. Valor por defecto: `first_time_contributors`.
> - Al crear la regla de PR, GitHub añade `require_extra_approval_for_unattributed_changes: true`;
>   sin efecto con 0 aprobaciones.

**T-01 · Pendiente**

> - El push directo a `main` (`GH013`) se comprueba en T-02 (§1.7).
> - El check `ci` empieza a existir con el PR de T-02; hasta entonces, ningún PR se puede fusionar
>   sin la excepción de Pedro.
> - Para T-12: CodeQL y la aprobación de los PR de forks pueden salir de los pasos manuales de
>   §3.4; la comprobación de las actualizaciones automáticas lee `enabled`.

**T-02 · Diferencias con la documentación e incidencias**

> - Incidencia de GitHub (25-11, de 15:55 a 16:52 UTC): errores 502 y de GraphQL al abrir y editar el
>   PR, y un primer push a `main` rechazado con «fatal error in commit_refs_rules» en lugar de
>   `GH013`. Se repitió tras resolverse.
> - `gh pr edit` usa GraphQL: la CLI de Menairos editará los PR por REST (ADR 0016).
> - Reintentar en bucle una escritura que no es idempotente (crear un PR) puede duplicarla; aquí se
>   creó una sola vez. A tener en cuenta en T-07 y T-08.
> - `code-scanning/default-setup` devuelve `languages: []` y `updated_at: null` hasta que termina el
>   análisis de configuración.
> - Con pre-commit instalado, un commit en una rama sin `.pre-commit-config.yaml` falla; se usó
>   `PRE_COMMIT_ALLOW_NO_CONFIG=1` solo para la prueba del push a `main`.

**T-02 · Pendiente**

> - Para T-03: el hueco de §0 (issues «desde T-03», pero el publicador llega en T-08).
> - Para T-10: los scripts `n1`/`n3` pasan a la plantilla `python-uv`.
> - Para T-12: CodeQL por la API, comprobado; puede salir de los pasos manuales de §3.4.

**T-03 · Pendiente**

> - Archivar en el Project los documentos que ya viven en el repo (lo hace el chat tras fusionar).
> - Pedro revisa en el PR, sobre todo, la tabla de tipo y reversibilidad de
>   `docs/decisiones/README.md`.

**T-04 · Diferencias con la documentación**

> - `plugins/loading.md` y `plugins/org.md` no coinciden para un marketplace `github` con plugin de
>   ruta relativa; en la práctica (A1) carga en local solo con el `settings.json` del proyecto.
> - En la nube, con el marketplace registrado por el script, el `enabledPlugins` del repo también
>   surte efecto (el plugin aparece con Scope `user` y `project`).
> - Los plugins sincronizados desde claude.ai («Synced from claude.ai», por ejemplo
>   `cowork-plugin-management@synced`) llegan a las sesiones en la nube. No se probó con Menairos.

**T-04 · Pendiente**

> - Tras fusionar: quitar el ref de `.claude/settings.json` de `menairos-prueba` y cambiar el script
>   del entorno `menairos-prueba` a `"pdromer0/menairos"` sin ref.
> - La capa nube de T-12 genera ese script.
> - Actions, en T-26.
> - La versión del plugin durante el desarrollo, en T-22.
> - La línea de instalación del `README`, cuando se documente cómo se instala Menairos.

**T-05 · Diferencias con la documentación y hallazgos**

> - JSON Schema 2020-12 cuenta `1.0` como entero, y `jsonschema` evalúa `pattern` con `re` de
>   Python: `$` acepta un salto de línea final (`"T-01\n"` pasaba `^T-[0-9]{2,3}$`) y `\d` admite
>   cifras que no son ASCII. Por eso los patrones usan `[0-9]` y el código rechaza el `1.0` y el
>   salto final.
> - `yaml.safe_load` se queda en silencio con el último valor de una clave repetida. `tomllib` ya da
>   error («Cannot overwrite a value»).
> - El hook `check-yaml` de pre-commit también rechaza las claves repetidas, así que esos casos van
>   dentro del test y no en `tests/data/`.
> - El `\S` de Python no cuenta U+FEFF como espacio, y ECMA-262 sí: «no vacío» usa `[^\s\uFEFF]`.
> - `[a-z0-9._-]+` dejaba pasar ramas que git rechaza (`a..b`, `.x`, `x.`, `x.lock`, comprobado
>   con `git check-ref-format --branch`).
> - `diseno.md` §3.3 contaba «marcada» entre los campos del fichero de decisiones; la tabla de 2.2 se
>   había quedado atrás en `area`, `modelos`/`revisores`, `modulos` y `especificacion`. Corregido.

**T-05 · Pendiente**

> - Para T-06:
>   - `quien: codex` solo en modo manual (A4, decisión de Pedro);
>   - A01 tiene que mirar el documento antes de aplicar los valores por defecto;
>   - `spec validar` reutiliza `load_document`, `validate`, `Issue` y `format_path`.
> - Para T-09: dónde viven las plantillas (`abiertas.md`; cerrado en T-09, T-09-D1).
> - Para T-21: el nombre del fichero de decisiones frente a su `tarea` (hecho en T-21: D03).
> - Casos conocidos que no se tratan: una `ventana_horaria` con inicio igual al fin, y las plantillas
>   que no existen (E13).
> - El `$id` de los esquemas no se fija a la etiqueta con `v3.0.0` (decisión de Pedro, T-28): queda para
>   el H1.
> - El grep de los nombres de los proyectos anteriores lo lanza Pedro o el chat: esta sesión no
>   los conoce y no escribió ninguno.

**T-06 · Diferencias con la documentación y hallazgos**

> - **`POST /markdown`:** no da `id` a los encabezados, así que no sirve para comprobar anclas. La
>   API de contenidos con HTML sí los da.
> - **La regla de 2.3** («se quitan los signos de puntuación salvo guiones») era incompleta:
>   - GitHub conserva `_` y las marcas combinantes;
>   - quita los símbolos, los emoji, los tabuladores, el espacio de no separación y cifras como `①`;
>   - descodifica las entidades;
>   - ignora las imágenes;
>   - un sufijo que choca añade otro (`repetido-1-1`).
>
>   2.3 está corregida. El `\w` de Python no sirve: quita las marcas y conserva `①`. Hace falta
>   `\p{L}\p{M}\p{Nd}\p{Pc}`, el `\p{Word}` de Ruby.
> - **A04** ya estaba usado en §4.5 para las fases «a revisar», que pasa a A05.
> - **T-001 y T-01** cumplían los dos el patrón del id y eran ids distintos.
> - **argparse:**
>   - calcula el `prog` de las subórdenes con `prefix=""`, así que un `prefix or "uso: "` repetía
>     «uso:» tres veces;
>   - con `allow_abbrev`, `--js` valía por `--json`.
> - **Caracteres invisibles:** escribir `"\ufeff"` en el código acabó, en este entorno, como un BOM
>   literal invisible en el fichero. Lo detectó una versión incorrecta cuyo texto no aparecía.

**T-06 · Pendiente**

> - **Para T-10:** E13, contra las plantillas de stack del paquete.
> - **Para T-22:** si `uv tool install` respeta el `uv.lock` (`abiertas.md`).
> - **Para T-15:** A05 (antes A04).
> - **Sin verificar con GitHub:** si `##` vacío cuenta para los repetidos, y el orden «`a`, `a-1`,
>   `a`» (T-06-D17).
> - **El grep de los nombres de los proyectos anteriores:** lo lanza Pedro o el chat. Esta sesión no
>   los conoce y no escribió ninguno.

**T-07 · Diferencias con la documentación y hallazgos**

> - **Ayuda de `gh api`:** sin `--slurp`, `--paginate` no junta las páginas en un solo JSON. Con él
>   haría falta una versión reciente de `gh` que en la nube no está comprobada.
> - **El `Link` de GitHub** cambia `repos/{dueño}/{repo}` por `repositories/{id}`: quien siga las
>   páginas no puede reconstruir la URL a mano, y el doble tiene que aceptar las dos formas.
> - **`--input` y `-f`** cambian el método por defecto de `gh api` a POST: el envoltorio pasa
>   siempre `--method`.
> - **`gh api` también sustituye `:owner`, `:repo` y `:branch`** en la ruta (lo dice su código, no
>   su ayuda): un nombre de etiqueta como `estado:repo` sin codificar iría a otra ruta.
> - **Patrón del `DELETE`:** sin prohibir los tramos `..`, `repos/x/../issues/1/…` lo pasaría, con
>   `..` como nombre de repo. Por eso las rutas rechazan `.` y `..`.

**T-07 · Pendiente**

> - **Para T-08:**
>   - verificar la ruta de «blocked by» y, si cambia, el patrón de `_ALLOWED_DELETES` y las rutas
>     del doble a la vez;
>   - ampliar el doble con lo que necesite, sin relajar su «más estricto ante la duda»;
>   - los tests de `spec publicar` usan la fixture `doble_github`.
> - **Versión de `gh` en la nube:** Pedro la mira con `gh --version` en una sesión en la nube, o se
>   cierra en T-22 (`abiertas.md`).
> - **Un ancla del anexo de T-06** («istanbul» con U+0307 tras la i) lleva la marca combinante
>   literal, porque es el ancla que dio GitHub. Ya estaba en `main`, y T-07 no la toca.
> - **El grep de los nombres de los proyectos anteriores:** lo lanza Pedro o el chat. Esta sesión no
>   los conoce y no escribió ninguno.

**T-08 · Diferencias con la documentación y hallazgos**

> - **La documentación de issue-dependencies no dice qué issue devuelven** el `POST` y el `DELETE`:
>   es el bloqueado. Tampoco da la forma del 422, que solo trae `message`.
> - **GitHub guarda el cuerpo tal como llega, CRLF incluido**: quien busque la marca anclada al
>   final de la línea tiene que pasar antes a LF.
> - **2.4 decía «Milestone «Hito N — título»»**, pero el `titulo` del YAML ya empieza así (P4).
> - **La revisión a la contra del plan** encontró, entre otros:
>   - escribir sobre una lectura de minutos antes, que podía deshacer un `en-curso`;
>   - una prueba con un número de issue como `issue_id`, que podía escribir fuera del repo de
>     prueba;
>   - que el listado de bloqueantes tenía que incluir los cerrados;
>   - que el CRLF tenía que pasarse a LF antes de buscar la marca.

**T-08 · Pendiente**

> - **Para Pedro, tras fusionar:**
>   - publicar el hito 0 en `pdromer0/menairos` con `uv run menairos spec publicar`, con `--seco`
>     delante (el de arriba es el de esta rama);
>   - cerrar los issues de T-01 a T-08 con un enlace a su PR (§0). `spec publicar` nunca cierra
>     nada.
> - **En menairos-prueba quedan:**
>   - los issues #4 a #7 del ejemplo, abiertos;
>   - el milestone #1;
>   - las 12 etiquetas.
>
>   Pedro puede cerrarlos cuando quiera. Si se publicara otra vez el ejemplo, no se duplicaría nada.
> - **Para T-09:** unificar la plantilla de issue «Tarea» con el cuerpo generado (`abiertas.md`;
>   cerrado en T-09, T-09-D2).
> - **Para T-19:** el `desfase` puede reutilizar `task_issues` (la marca y la huella).
> - **Sin probar en real**, para no crear etiquetas que no se pueden borrar:
>   - los límites de longitud de GitHub (50, 256 y 65 536), que salen de su documentación y de sus
>     mensajes de error;
>   - asignar un milestone cerrado a un issue nuevo.
> - **Al reescribir un cuerpo**, las casillas marcadas a mano se pierden; el aviso `cuerpo-reescrito`
>   lo dice.
> - **El grep de los nombres de los proyectos anteriores:** lo lanza Pedro o el chat. Esta sesión no
>   los conoce y no escribió ninguno.

**T-09 · Pendiente**

> - T-15 (`spec nuevo`) decide dónde se escribe cada plantilla y qué valores pasa.
> - **Para Pedro:** `spec validar` no salta los comentarios HTML. Si alguien deja comentado un
>   `- ✅ …` en «Validación funcional», o un `###` en `abiertas.md`, E10 lo cuenta como comprobación
>   y E11 como punto. Las plantillas evitan esas líneas en sus comentarios; arreglarlo en
>   `markdown.parse` cambia E10 y E11, y queda para una tarea de `spec validar` (por ejemplo T-18).
> - No se migran los documentos del propio Menairos a las plantillas (decisión del encargo).

**T-10 · Pendiente**

> - T-11: escribir sin sobrescribir, con el bit de ejecución, y `uv sync` antes del primer commit.
>   T-13: provocar las comprobaciones por `salta`. T-20: `Stop` lanza `scripts/n2.sh` y
>   `PostToolUse` usa `Contract.format_command`. T-22: la orden de `tests_commands`.
> - **Para Pedro:** los scripts necesitan bash 4 y el `realpath` de GNU: no van en un macOS de serie.

**T-11 · Pendiente**

> - T-12: las capas github y nube sobre los mismos pasos; el «repo existe en GitHub pero no en local,
>   y al revés» de 3.7. T-14: `/preparar-entorno` lee `--json` y resuelve los conflictos con Pedro.
> - Cuando llegue una segunda plantilla de lenguaje, la tabla de D1 pasa al manifiesto.

**T-12 · Diferencias con la documentación**

> - `PUT …/fork-pr-contributor-approval` guarda el cambio, pero la lectura inmediata puede dar el
>   valor anterior (P14). `PATCH …/default-setup` funciona sin `languages`.

**T-12 · Pendiente**

> - **Pedro:** probar el script en la nube (o en T-22) y elegir el repo de T-27 (`abiertas.md`).
> - Crear el repo, el primer push y P15 solo se han probado con el doble. Las relecturas tras escribir
>   no hicieron falta en GitHub después de añadirlas. El push por SSH puede pedir la clave.
> - T-13 lee el ruleset con `ruleset_differences`; T-14 sigue el nuevo orden de 3.5.

**T-21 · Pendiente**

> - T-22: `/implementar` llama a esta orden tras escribir el fichero de la tarea.
> - `menairos informe` (hito 5) puede reutilizar el resumen por `decidido_por` y las marcadas.

**T-19 · Pendiente**

> - **Pedro:** decidir si `dependencias-sin-publicar` debe parar.
> - **`spec publicar`, anterior a T-19:** una marca con miles de cifras en `hito=` hace fallar `int()`,
>   y esa orden lee los issues de cualquiera. Arreglarlo cambia qué cuenta como marca.
> - El cuerpo publicado aún dice «el del hito»: cambiarlo reescribe el cuerpo de los issues abiertos.
> - T-22: ver `CLAUDE_CODE_REMOTE` desde Bash en la nube. T-26: el id de la App (`abiertas.md`).

**T-20 · Pendiente**

> - T-22: `/implementar` puede suponer los hooks activos; el modo automático (H1) cambiará el mensaje
>   del anti-bucle a «escala». T-26: probar los hooks en Actions. Pedro: la orden de instalación del
>   aviso (`uv tool install git+https://github.com/pdromer0/menairos`) vale hasta que haya etiqueta.

**T-22 · Pendiente**

> - **Pedro, antes:** la CLI y el plugin en local (`--scope user`; el marketplace apunta a una rama
>   borrada) y renovar la caché de la nube.
> - **Pedro:** decidir si la prueba de humo basta para el cuarto criterio (la siguiente tarea crítica
>   es T-25) y cerrar #30; después, T-23. **T-28:** volver a fijar `version`.

**T-13 · Pendiente**

> - **CI:** el test lento compila gitleaks la primera vez en un entorno limpio; hay que mirar cuánto
>   tarda la N3 del CI con él (límite de 15 minutos).
> - T-14: `/preparar-entorno` lanza `menairos entorno comprobaciones` (paso 5 de 3.5). No hay prueba de
>   la N3 dentro de la copia en una nube.
> - El primer `uv sync --frozen` y el de gitleaks no se midieron en frío.

**T-24 · Diferencias con el plan**

> - La versión incorrecta 7 («no pasar CRLF a LF») no se podía hacer fallar: `markdown.parse` ya
>   trocea los CRLF. Se quitó `normalize_body` (D17) y el test de CRLF queda como guarda.
> - D8 se midió contra lo que el informe nuevo escribiría, no contra «cualquier veredicto distinto de
>   pendiente» (D16): así se puede regenerar tras `cierre --aprobar`.

**T-24 · Pendiente**

> - **T-25:** `cierre --aprobar` lee el formato de 6.2 (`### T-xx-Dn`, `Veredicto:`, `- [ ]`).
> - **T-27:** crear `tests/demo/` y el repo de prueba: hasta entonces, las 3 ✅ de `hito-0.md` fallan.
> - **Disparadores:** el `disparadores.sh` del método v2 no está en el repo; solo `mutante` tiene su
>   disparador escrito y ninguno se evalúa por código (D7). Decidir si hace falta.
> - **Métricas:** solo cuentan los PR de la rama del YAML (D10); un `fix/…` posterior sale «sin PR».
> - **403:** la skill atribuye cualquier 403 de `en-curso` a la app (D20), y el ciclo de `AGENTS.md`, que
>   sigue Codex, aún no para. Llevarlo ahí exige cambiar también la plantilla `base`.

**T-14 · Pendiente**

> - **Pedro:** borrar `pdromer0/menairos-demo` a mano si no se usa en T-27; no queda nada por la API.
> - **T-27:** decidir el repo (`abiertas.md`); la demo ya tiene el ruleset, y la especificación de
>   `/crear-spec` tiene que estar en `main` antes de crearlo.
> - **Criterio 3** (publicar la especificación) solo está probado con el texto y sus tests: la demo no
>   tiene especificación. **Criterio 2:** los 8 minutos son un total, sin desglose.
> - **Paso 7 y «aprobada»:** hoy lo dice Pedro; lo sustituirá la marca de T-15/T-16.

**T-23 · Diferencias con el plan y con la especificación**

> - 5.6 nombra `uv sync` después de la etiqueta; va antes (D12). Si `uv sync` falla, repetir no lo
>   reintenta (`main` ya está al día): el error dice que lo ejecute a mano.
> - `abiertas.md` no tenía una entrada de la excepción de «blocked by»; se actualizan 2.4 y este anexo.
> - **La copia aislada de un agente sale de la rama por defecto**, no de la sesión que lo lanza (documentación
>   de Claude Code, «Configure subagents»): `mutante` empieza con `git switch --detach SHA`. No se ha
>   lanzado un subagente real para verlo.

**T-23 · Pendiente**

> - **#22 y otros issues de tareas ya fusionadas** pueden llevar todavía `en-curso`: `sincronizar N` lo
>   quita al lanzarlo (sin hacerlo aquí: no era el encargo).
> - **Caso real de PR abierto:** probar `sincronizar` con el PR de esta tarea mientras esté abierto
>   (debe parar con `pr-sin-fusionar`).
> - **`mutante`:** la prueba real del agente (la copia aislada y su `switch --detach`) se hará al activar
>   el módulo.
> - **Otros stacks:** solo `python-uv` tiene paso de dependencias (D7).

**T-15 · Pendiente**

> - **Pedro:** borrar `~/proyectos/spec-prueba` a mano.
> - **T-16, T-17 y T-18:** `--mvp`, `--siguiente` y la marca «aprobada/publicada» (hoy `null`).
> - **Por decidir:** si la skill debe pedir que la fase 8 enumere lo decidido sin preguntar (nota b), y
>   si guía el número de hitos en la fase 7 (nota a).
> - **Si se repite la prueba real:** con el texto corregido de la skill.

**T-16 · Pendiente**

> - **Pedro:** borrar el MVP de juguete (lo hace él). **Propuesta:** guardar en el estado una huella del MVP
>   (su primer commit) y compararla al anotar: cierra del todo que `--anotar` anote otro repo, pero cambia el
>   formato del estado. Tope del inventario: `abiertas.md`.
> - **No probado:** de la fase 2 en adelante en una sesión real. **T-17 y T-18:** `--siguiente` y la marca
>   «aprobada/publicada» (hoy `null`).
>
> **Después (2026-12-01, `fix/codeql-t16`):** corregidas en el código las 4 alertas de CodeQL del PR #51.

**T-25 · Pendiente**

> - **Pedro, antes de T-28:** si CodeQL tiene que ser obligatorio, en el ruleset o en `cierre`; y si, con
>   varios checks del mismo nombre, vale el más nuevo (D26).
> - **`spec publicar` y `entorno github`:** tras un 2xx ilegible, la primera dice «No se guardó» y la
>   segunda no avisa de que el cambio pudo guardarse. Es anterior a T-25 y pide su propia tarea.
> - **No probado en real:** si la API se salta un `ci` en rojo, un 403 en la etiqueta o la Release (T-26),
>   `corregir` y las lecciones, la fila del índice de los ADR (allí no hay índice) y otras formas de partir
>   la orden.
> - Los proyectos ya generados no reciben las reglas nuevas (solo `menairos-prueba`). **T-27:** el test
>   `tests/demo/test_cierre.py`. Los restos de la prueba se quedan, salvo que Pedro los quite.

**T-18 · Pendiente**

> - **Prueba real con Codex** y qué instrucciones del proyecto recibe cada revisor (`abiertas.md`).
> - **Resumen de la fase 8 desfasado** tras aplicar hallazgos: en T-17 o tras el hito 0 (`abiertas.md`).
> - **T-27:** la publicación real, con el repo y desde `/preparar-entorno`, y `tests/demo/test_cierre.py`.
> - **Pedro:** borrar `~/proyectos/spec-prueba` a mano.

**T-26 · Pendiente**

> - **Pedro** (P6): cerrar el PR #15 sin fusionar, desactivar `t26-codex.yml` y borrar los dos secretos.
>   Borrar un secreto de Actions no revoca el token de Claude ni la clave privada de la App. La etiqueta
>   `prueba-app-1` y su Release se quedan.
> - La comprobación del id de la App en `is_trusted`, con su test (`abiertas.md`).
> - **Sin probar:** los hooks dentro de Actions (anotado en T-20 para esta tarea) y `CLAUDE_CODE_REMOTE`
>   allí; pasan al H1 con el resto de `hito-1-notas.md`.

**T-17 · Pendiente**

> - **Probar en real** «(Corrige …, #M)» y el cierre de Backlog, con un repo (H1).
> - **Menairos mismo:** su `hitos.md` no pasa la fase 7 (faltan los `###` «Objetivo», «Contenido» y
>   «Demo funcional»; `## Hito 1 — …` sí está); se rehace en el H1.
> - **Pedro:** borrar `~/proyectos/spec-prueba` a mano.

**T-27 · Pendiente**

> - **Una tarea de corrección de `--comprobar`**, antes de T-28 (sin crear).
> - **Pedro:** si quiere el cuerpo de #35 al día, `menairos spec publicar` (D5).

**T-28 · Pendiente**

> - El cierre con `/cerrar-hito 0`, que completa esta entrada.
> - El parche v3.0.1 sube la versión en `pyproject.toml` y en `plugin.json`.
> - Entre la fusión de este PR y `cierre --aprobar`, `spec nuevo` escribe `version = "3.0.0"` y fija el
>   marketplace a `v3.0.0`, que aún no existe.
> - **Para el H1:** nada impide publicar una etiqueta sin subir la versión del paquete y del plugin (el
>   test solo exige que coincidan); `cierre` podría comprobar que la etiqueta nueva es `v` + esa versión.

## Disparadores del método

Estado de cada módulo en `menairos.toml` y su disparador escrito. Los disparadores se evalúan a mano.

| Módulo | Estado | Disparador | Evaluación |
| --- | --- | --- | --- |
| revisor_plan | activo | sin disparador definido | a mano |
| mutante | inactivo | más de 2 versiones incorrectas por tarea, o el árbol se ensucia (5.7) | a mano |
| orquestador | inactivo | sin disparador definido | a mano |
| auto_merge | inactivo | sin disparador definido | a mano |

## Lecciones del método

Cambia «Ninguna.» por una lista, con un elemento `- …` por lección sobre Menairos: `menairos cierre --aprobar` abre un issue por cada una en el repo de Menairos.

Ninguna.
