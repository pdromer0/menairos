# Lecciones

Reglas aprendidas al construir Menairos, reutilizables entre tareas. El anexo de cada tarea cuenta
qué pasó; aquí queda la regla que sale de ahí. Cada lección indica la tarea de origen y las
tareas a las que afecta.

## GitHub y su API

- **Lo que se ajusta en la web se comprueba después por la API**, no se da por puesto (lección de
  un proyecto anterior; aplicada en T-01).
- **La API puede no coincidir con su documentación: se comprueba leyendo los campos de la
  respuesta, no el código HTTP.** Por ejemplo, `GET /repos/{o}/{r}/automated-security-fixes` con
  las actualizaciones desactivadas devuelve `200` con `{"enabled": false}`, no el `404`
  documentado. *Origen:* T-01. *Afecta a:* T-12 (`--comprobar`).
- **Antes de dar por imposible un paso manual, se busca su ruta en la API.** La aprobación de los
  PR de forks y CodeQL tienen API, aunque la especificación los tenía como pasos en la web.
  *Origen:* T-01 y T-02. *Afecta a:* T-12 y T-14.
- **Un ajuste que necesita contenido se activa cuando el contenido existe**: el check obligatorio
  `ci` se puede exigir antes de que corra, pero CodeQL necesita código en la rama por defecto y
  `default-setup` devuelve `languages: []` hasta que termina su primer análisis. *Origen:* T-01 y
  T-02.
- **Órdenes de `gh` que usan GraphQL**, como `gh pr edit`, fallan donde GraphQL falla (la nube, o
  una incidencia de GitHub): en la CLI, siempre `gh api` por REST (ADR 0016). *Origen:* T-02.
  *Afecta a:* T-07 y todas las órdenes que escriben en GitHub.
- **Reintentar en bucle una escritura que no es idempotente puede duplicarla** (crear un PR, un
  issue o un milestone): antes de reintentar, se comprueba si la primera llegó a hacerse.
  *Origen:* T-02. *Afecta a:* T-07, T-08 y T-25.
- **Ante errores raros de GitHub (502, errores internos), se mira su página de estado antes de
  depurar**, y lo que salga durante una incidencia no cuenta como comprobación. *Origen:* T-02.
- **`POST /markdown` no pone `id` a los encabezados**: para ver las anclas que GitHub calcula, se
  lee un fichero ya subido con la API de contenidos y `Accept: application/vnd.github.html+json`
  (vale con una rama, `?ref=`). *Origen:* T-06. *Afecta a:* T-09 y T-24.
- **`gh api --include` da el código HTTP, las cabeceras y el cuerpo también en un error**, por
  stdout (y sale con 1): el código se lee de la línea de estado, no del texto de stderr. La línea
  de estado acaba en LF y las cabeceras en CRLF. *Origen:* T-07. *Afecta a:* todo lo que use
  `menairos.github`.
- **Las URLs del `Link` de la paginación usan `repositories/{id}`**, no `repos/{dueño}/{repo}`: se
  siguen tal cual, sin rehacerlas, y un doble tiene que aceptar las dos formas. *Origen:* T-07.
  *Afecta a:* T-08, T-19.
- **`--input` y `-f` cambian el método por defecto de `gh api` a POST**: se pasa siempre
  `--method`. *Origen:* T-07.
- **Las dependencias entre tareas del hito solo se gestionan en el YAML (`depende_de`)**:
  `spec publicar` las sincroniza en cada ejecución, así que una relación «blocked by» que se añada
  a mano entre dos issues del hito se quita en la publicación siguiente. Las relaciones con otros
  issues no se tocan. *Origen:* T-08 (decisión de Pedro). *Afecta a:* T-19, T-22, T-25 y al
  trabajo de Pedro en la web.
- **Una dependencia «blocked by» se crea con el `id` del issue que bloquea, no con su número**, y
  la respuesta es el issue **bloqueado**:
  - un duplicado da 422 con solo un `message`, sin `errors`;
  - el listado incluye los bloqueantes cerrados.

  *Origen:* T-08. *Afecta a:* T-19 y T-23.
- **Los `id` de GitHub son globales**: para probar una ruta con un id que no exista se usa `0`,
  nunca un número pequeño inventado, que puede ser el de un issue real de otro repo. *Origen:* T-08
  (revisión del plan). *Afecta a:* toda verificación contra la API.
- **GitHub guarda el cuerpo de un issue tal como llega, también con CRLF**: quien busque en él una
  línea anclada al final (como la marca) pasa antes de CRLF a LF. *Origen:* T-08. *Afecta a:* T-19
  (`desfase`).
- **Lo que escribe otra persona no está solo en los comentarios**: también en el título y el cuerpo
  de un issue o un PR, y en el título de un issue que bloquea a otro. Todo pasa por un solo filtro o
  no sale. El autor puede ser `null`. *Origen:* T-19. *Afecta a:* T-22, T-23, T-26 y los revisores.
- **Un login se compara entero, en ASCII y con su `type`**: en Python, el signo Kelvin (U+212A) en
  minúsculas es `k`. *Origen:* T-19.
- **Al listar PR, un `head` sin `dueño:` no filtra nada**: GitHub lo ignora y da los de cualquiera,
  con sus textos. Se pasa `head=dueño:rama` y `state=all`, y el `--jq` deja fuera los textos.
  *Origen:* T-22 (revisión del plan; probado con la API). *Afecta a:* T-23, T-24 y T-25.
- **Prohibir `gh` no basta para que pase todo por el filtro**: las sesiones en la nube traen
  herramientas que leen issues y PR. La regla es una sola vía (`menairos contexto`), y la
  prohibición es para todas las demás. *Origen:* T-22. *Afecta a:* T-23, T-26 y los revisores.
- **Lo que se lee al principio de una orden larga puede haber cambiado al escribir**: antes de un
  `PATCH` se vuelve a leer el issue, para no deshacer un `en-curso` o una edición hecha entretanto.
  *Origen:* T-08 (revisión del plan). *Afecta a:* T-23 y T-25.

- **GitHub tarda unos segundos en mostrar algunos ajustes**: en la prueba real guardó la política
  de los PR de forks, pero la lectura inmediata dio la anterior. Si tras escribir un ajuste sigue
  saliendo como pendiente (o da un 404), se repite solo el `GET` (hasta 3 veces, con esperas de 1, 2
  y 4 s) y nunca la escritura. Lo mismo al crear el repo y subir `main` (esto, solo probado con el doble).
  *Origen:* T-12 (P14 y P15, decisiones de Pedro). *Afecta a:* T-13, T-14 y toda escritura que se
  comprueba después.
- **`gh repo create` usa GraphQL**, hace push de `HEAD`, sea cual sea la rama, y puede fallar entre
  crear el repo y subirlo. Se usan `POST /user/repos`, `git remote add` y un push de
  `refs/heads/main:refs/heads/main`. *Origen:* T-12 (P2, decisión de Pedro).
- **Las actualizaciones automáticas de Dependabot solo se desactivan con un `DELETE`**: el `PATCH`
  del repo no documenta ese campo, aunque el `GET` lo devuelva. *Origen:* T-12.
- **Un push va a todas las URL de `origin`**, y `git remote get-url` sin `--all` solo enseña la
  primera. Antes de publicar se miran todas, las de lectura y las de push. *Origen:* T-12 (revisión
  del plan).
- **Para que git use solo la sesión de `gh` por HTTPS**, se vacía antes la lista de helpers
  (`-c credential.helper=`) y se pone `GIT_ASKPASS=""`: VS Code lo define en su terminal y git lo
  usa aunque `GIT_TERMINAL_PROMPT` sea `0`, así que puede quedarse esperando. Solo en el push: los
  hooks de un commit pueden necesitarlo. *Origen:* T-12 (reproducido).
- **`push.followTags` sube también etiquetas**, y `push.recurseSubmodules`, submódulos: un push que
  publica lleva `--no-follow-tags` y `--recurse-submodules=no`. *Origen:* T-12 (`/code-review`).
- **CodeQL `configured` con `languages: []` aún no ha analizado nada**, y activar su configuración
  por defecto desactiva uno avanzado. El `analysis_key` de la configuración por defecto empieza por
  `dynamic/github-code-scanning/codeql`. Sin `languages` en el `PATCH`, GitHub los elige: en
  `menairos-prueba`, `actions` y `python`, en unos 45 s. *Origen:* T-12.

- **Con una excepción en el ruleset, el `ci` obligatorio no frena a quien la tiene:** GitHub dice que
  puede «bypass any branch protections and merge that pull request». Quien fusione con esa sesión
  comprueba los checks del commit exacto y pasa su `sha` al fusionar. *Origen:* T-25 (documentación;
  no se probó si la API lo hace sin pedirlo). *Afecta a:* T-28 y el modo automático.
- **Que el ruleset no exija un check no quiere decir que se pueda fusionar con él en rojo:** solo
  exige `ci`, y el #51 se fusionó con CodeQL en rojo. Quien fusione mira todos los checks y estados
  del commit, en todas sus páginas (son un objeto con `total_count`, no una lista). El `state`
  combinado no sirve: sin ningún *commit status* es `pending`. *Origen:* T-25 (P14; leído en nuestros
  dos repos). *Afecta a:* T-28 y el modo automático.
- **`POST /releases` crea la etiqueta que falte, en la rama por defecto:** la etiqueta se crea antes, y
  si falla no se intenta la Release. *Origen:* T-25 (documentación). *Afecta a:* T-26 y T-28.
- **Un 403 puede ser un límite de uso:** antes de tratarlo como falta de permiso se mira si es
  `RateLimited`. *Origen:* T-25.

## Comprobaciones

- **Si una acción cambia un estado que sale en el JSON, un test mira ese campo después de la acción**:
  `cierre` fusionaba bien, pero decía `"fusionado": false` porque el dato era de antes. Los tests
  miraban GitHub y los pasos, no ese campo. *Origen:* T-25 (prueba real). *Afecta a:* toda orden que
  escribe.
- **El error de una lectura no dice si la escritura anterior se hizo**: tras una fusión dudosa, un 403
  al leer el PR acababa en «No se guardó». Y un 2xx ilegible es una escritura aceptada. *Origen:*
  T-25 (`/code-review`). *Afecta a:* toda orden que escribe; `spec publicar` y `entorno github` aún
  dicen «No se guardó», o no avisan, tras un 2xx ilegible.
- **Tras corregir una revisión se repiten todas las versiones incorrectas**: 9 ya no se podían aplicar
  y otra dejó de fallar porque una regla nueva la tapaba. *Origen:* T-25. *Afecta a:* las críticas.
- **Los textos que escribe Pedro se prueban con los espacios que pondría él**: en la prueba real
  escribió `Versión:  0.1.0`, con dos. El lector lo aceptaba, pero ningún test lo comprobaba.
  *Origen:* T-25 (prueba real). *Afecta a:* lo que lee un fichero que se marca a mano.
- **Una orden que sube y fusiona lee de un commit, no del disco:** si acepta cualquier commit local,
  mete en `main` lo que nadie revisó. Para reconocer un intento cortado se compara el contenido, no
  los nombres de los ficheros, y el resultado no puede depender del día. *Origen:* T-25 (revisión
  del plan).
- **Para probar que repetir es seguro se corta en cada escritura,** de dos formas (rechazada, y
  guardada con un 502), y se compara el estado final con el de una ejecución sin fallos. *Origen:*
  T-25. *Afecta a:* toda orden con varias escrituras.
- **Una barrera de solo lectura en el cliente de GitHub no cubre git ni el disco**: cada forma de
  escribir necesita la suya, y el doble tiene que verla (`git -c … push`, `.git/config` y las refs).
  *Origen:* T-12 (revisión del plan).
- **Un test que ejecuta un script con programas falsos usa un `PATH` cerrado**: si los falsos solo
  van delante, quitar uno deja a la vista el de verdad. Tampoco debe basarse en permisos como
  `0555`, porque en la nube los tests corren como root. *Origen:* T-12.
- **Una comparación con ajustes reales va en los dos sentidos y con las diferencias declaradas**: si
  los datos solo traen lo que el código ya conoce, no detecta un ajuste olvidado. *Origen:* T-12.
- **Una comprobación deliberada vale solo si el fallo cae dentro de lo que la herramienta
  revisa**: un error de tipos en un fichero fuera del `include` de pyright no hace fallar nada
  (lección de un proyecto anterior; repetida en T-02). *Afecta a:* T-13.
- **Para probar que una barrera impide lanzar un programa real sin lanzarlo**, la versión incorrecta
  que quita la barrera se ejecuta con un programa falso primero en el `PATH`. *Origen:* T-07
  (`gh`). *Afecta a:* T-13.
- **Un hook en verde no dice qué revisó**: los scripts de comprobación dicen siempre qué
  ejecutan. *Origen:* lección de un proyecto anterior; aplicada en T-02.
- **Los datos de un test tienen que tener la forma real**: el test del CRLF pasaba aunque el cuerpo
  no se normalizara, porque la marca era la última línea sin salto final; la web deja también un
  CRLF detrás. Lo destapó la versión incorrecta. *Origen:* T-08.
- **Para verificar en real una escritura que el deny de `.claude/settings.json` impide desde el
  shell** (un `DELETE`), se usa la propia orden de la CLI, que pasa por la lista de
  `menairos.github`, y no un script que esquive el deny. *Origen:* T-08 (P5).
- **CodeQL marca `"dominio" in texto` también en los tests** («Incomplete URL substring
  sanitization», alta), aunque no valide ninguna URL: el test compara con la URL completa, tomada
  de la constante del módulo, y no con el dominio suelto. La alerta se corrige en el código, no se
  descarta. *Origen:* T-11 (PR #39).
- **CodeQL marca los datos sensibles por el nombre**: una variable, función, atributo o constante con
  «secret» es una fuente aunque solo guarde un estado (`limpio`, `con_hallazgos`), e imprimirlo es una
  alerta alta («clear-text logging»). Se nombra por lo que guarda (`Mvp.scan`, `_SCAN_STATES`), sin
  cambiar la clave del TOML ni la CLI. De qué nombre sale cada alerta se ve en el SARIF del análisis
  (`Accept: application/sarif+json`). Tampoco ve el estado que se arrastra entre líneas: marcó la
  expresión de comentarios del inventario, que no daba ningún E14 falso. *Origen:* T-16
  (`fix/codeql-t16`).
- **CodeQL toma por secreto una variable cuyo nombre contiene `secret`, `trusted` o
  `confidential`** (salvo detrás de `is_`), y lo que se le asigna llega a un `print` como un
  «clear-text logging» aunque sea un número de PR. Se nombra por lo que guarda (`allowed`,
  `author_allowed`), sin descartar la alerta en GitHub. *Origen:* T-05 (T-05-D30, decisión de
  Pedro, 2026-12-05/06). *Afecta a:* todo código que guarde quién es de confianza.
- **La comprobación y la fusión van encadenadas con `&&`**: con `;` o en órdenes sueltas, la fusión
  se hace aunque la comprobación falle. *Origen:* T-16 (sus alertas de CodeQL llegaron a `main`).
- **Un test sobre el propio repo de Menairos no puede suponer que el método nunca se usará en
  él**: el de T-15 exigía que no hubiera `.menairos/estado-spec.toml`, y `/crear-spec --siguiente`
  lo crea al especificar el H1 de Menairos (y `/validar-spec` lo necesita después). Se comprueba lo
  que importa, sin fases «a revisar» al acabar, no la ausencia del fichero. *Origen:* especificación
  del H1. *Afecta a:* los tests de `menairos spec` que miran el repo de Menairos.
- **Una revisión de la especificación en curso no debe poner en rojo la comprobación local**:
  durante `/validar-spec`, `test_el_propio_repo_valida` falla por E15 en cada turno mientras queda
  algún bloqueante abierto, y la N2 sale en rojo aunque no haya nada que arreglar fuera de las
  decisiones de Pedro. Debería tolerar E15 cuando hay una revisión en curso. La CI del PR seguiría
  parando la fusión con bloqueantes abiertos. *Origen:* segunda validación del H1 (`/validar-spec`).
  *Afecta a:* los tests que validan la especificación del propio repo.

## Contratos

- **Estricto ahora donde es barato**: relajar una regla de un esquema después no rompe ningún
  fichero; endurecerla sí, y es una versión mayor. Por eso un texto de solo espacios cuenta como
  vacío y `1.0` no vale como entero. *Origen:* T-05 (decisión de Pedro). *Afecta a:* T-06, T-21 y
  cualquier cambio de esquema.
- **JSON Schema 2020-12 acepta `1.0` como entero**: la comprobación estricta va en código, después
  del esquema. *Origen:* T-05.
- **El `if` de un `if/then` necesita el `required` de la clave que mira**: sin él, si la clave
  falta, la condición se cumple y el `then` se aplica igual. *Origen:* T-05.
- **Los patrones de JSON Schema se evalúan con `re` de Python, que no es ECMA-262**: `$` acepta un
  salto de línea final y `\d` admite cifras que no son ASCII. En los patrones, `[0-9]`; el salto
  final lo rechaza el código. *Origen:* T-05. *Afecta a:* T-06.
- **`yaml.safe_load` se queda con el último valor de una clave repetida, sin avisar**: los YAML de
  Menairos se leen con `load_document` de `menairos.schemas`, que lo convierte en un error.
  *Origen:* T-05. *Afecta a:* todo lo que lea YAML.
- **Lo que entra en una huella o en un contrato se revisa por sus consecuencias de producto.** En
  T-08 el cuerpo llevaba los títulos de las dependencias: renombrar una tarea reescribía el cuerpo
  de todas las que dependían de ella y borraba sus casillas marcadas. *Origen:* auditoría de T-08
  (decisión de Pedro, 2026-11-27). *Afecta a:* T-09, T-19 y cualquier formato que se guarde en
  GitHub.
- **Las anclas de GitHub conservan el `\p{Word}` de Ruby** (letras, marcas, cifras decimales y
  `_`), además de `-` y los espacios: el `\w` de Python no sirve, porque quita las marcas
  combinantes y conserva `①` y `²`. Las anclas se calculan con `menairos.markdown`. *Origen:*
  T-06. *Afecta a:* T-09 y T-24.
- **Lo que la CLI necesita en tiempo de ejecución va dentro de `src/menairos/`**: `uv tool install`
  solo instala el paquete. Se comprueba mirando el wheel. *Origen:* T-05. *Afecta a:* T-09 y T-10
  (plantillas).
- **La CLI tiene que aceptar lo que produce nuestra propia plantilla.** El PR de T-23 buscaba una
  línea `Closes #N`, pero la plantilla del PR tiene el apartado `## Closes #N`, que al poner el
  número es un encabezado: `sincronizar 46` dio `sin-issue` y no quitó `en-curso` del #32, aunque
  GitHub sí cerró el issue. Los tests usaban cuerpos escritos a mano; ahora uno parte del fichero
  `.github/pull_request_template.md` real, rellenado y sin rellenar. *Origen:* T-23 (corrección
  `fix/sincronizar-closes`). *Afecta a:* todo lo que lea el cuerpo de un PR o de un issue que
  escribe una plantilla nuestra.
- **Los documentos del propio Menairos tienen que seguir las plantillas que comprueba la CLI, o
  no se pueden reabrir sus fases.** El `diseno.md` de Menairos es anterior a las plantillas: usa
  «1. Arquitectura», «8. Riesgos»… y no tiene «Datos» ni «Entornos», así que `menairos spec fase
  cerrar 5` no lo acepta. En `/crear-spec --siguiente` del H1 no se pudo reabrir la fase 5, y los
  cambios de diseño fueron a `specs/hito-1.md`, que manda hasta que `diseno.md` se ponga al día.
  *Origen:* especificación del H1. *Afecta a:* la primera tarea del H1, que pone al día
  `diseno.md` con las secciones de la plantilla.

## Herramientas

- **Un script que deshace con `git checkout -- fichero` solo se lanza con el árbol limpio**: si el
  fichero tiene cambios sin commit, los pierde (el clasificador del modo auto lo paró). Las versiones
  incorrectas se aplican después de commitear. *Origen:* T-14.
- **Con pre-commit instalado, un commit en una rama sin `.pre-commit-config.yaml` falla.** Para
  una prueba puntual, `PRE_COMMIT_ALLOW_NO_CONFIG=1`. *Origen:* T-02.
- **La primera ejecución del hook de gitleaks compila gitleaks** con el Go que descarga pre-commit
  (unos minutos); las siguientes tardan segundos. *Origen:* T-02. *Afecta a:* T-10 y T-11 (aviso
  en la capa local).
- **`uv tool install` no usa `uv.lock`**: con el lock en jsonschema 4.20.0, instaló la 4.26.0, desde
  una ruta y desde `git+file` (uv 0.13.10). Las dependencias de la CLI llevan cota superior en
  `pyproject.toml`; las indirectas no se pueden fijar así. *Origen:* T-22.
- **En una cadena de órdenes con `;`, el código de salida es el de la última**: un `uv add` que había
  fallado pareció terminar bien. Lo que importa va solo o guarda su código (y, con una tubería,
  `set -o pipefail`). *Origen:* T-22.
- **Una rama creada desde `origin/main` la sigue** (`branch.autoSetupMerge`): se crea con
  `git switch --no-track` y se sube con el destino completo. *Origen:* T-22 (revisión del plan).
- **Las versiones de las herramientas se fijan con herramientas** (`uv add`,
  `pre-commit autoupdate`, `gh api` o `git ls-remote` para los SHA), nunca de memoria. *Origen:*
  T-02.

- **Un escape como `"\ufeff"` puede acabar escrito como el carácter invisible**, también en un
  heredoc o en la documentación: antes de commitear, se buscan los caracteres de las categorías
  `Cf`, `Mn`, `Zl`, `Zp` y `Zs` (salvo el espacio) y se dejan como escapes; en el código nuevo,
  mejor `chr(0x…)`. *Origen:* T-06; en T-09 pasó con U+2028, que es `Zl`.

- **Git no guarda carpetas vacías, y `spec validar` sale con 2 si falta `docs/decisiones/`**: el
  esqueleto de `spec nuevo` lleva un `README.md` en ella, y cualquier esqueleto nuevo lleva un
  fichero en cada carpeta que algo exija. *Origen:* T-15. *Afecta a:* T-16, T-17 y T-27.

## Forma de trabajar

- **El plan de una tarea crítica se revisa a la contra antes de enseñarlo**, con un subagente de
  contexto limpio que lee el código y la especificación. En T-08 encontró fallos de verdad: escribir
  sobre una lectura vieja y una prueba que podía escribir fuera del repo de prueba. *Origen:* T-08.
  *Afecta a:* las tareas críticas hasta que exista `revisor-plan` (T-22).
- **La criba de esa revisión a la contra va en una tabla** (hallazgo, qué se hace y por qué): Pedro
  ve de un vistazo qué entró en el plan y qué no. *Origen:* auditoría de T-08 (decisión de Pedro,
  2026-11-27). *Afecta a:* las tareas críticas hasta `revisor-plan` (T-22).
- **El revisor del plan es de solo lectura, también en `.git`**: nada que escriba en un repositorio,
  tampoco objetos sueltos. En T-08 del H1, `revisor-plan` lanzó `git merge-tree --write-tree` en la
  copia de `menairos-prueba` para ver si un PR chocaba con `main`: no cambió ramas ni ficheros, pero
  dejó objetos *tree* en `.git/objects` (con dos commits, `git merge-tree` escribe aunque no se le
  pida). Para eso basta el `mergeable` del PR por la API, o preguntar. *Origen:* T-08 del H1 (decisión de Pedro, 2026-12-07). *Afecta a:* `revisor-plan` y
  `revisor-spec`.
- **Una defensa ante ediciones a mano simultáneas se pregunta, no se incorpora**: cada una suma
  código y casos, y es Pedro quien decide si el riesgo lo merece. *Origen:* auditoría de T-08
  (decisión de Pedro, 2026-11-27). *Afecta a:* T-19, T-23 y T-25.
- **Si las correcciones tras `/code-review` pasan de unas 100 líneas de `src/`, se hace una segunda
  revisión ligera** antes de la N3: tantas líneas son código nuevo sin revisar. *Origen:* auditoría
  de T-08 (decisión de Pedro, 2026-11-27).
- **La entrada del anexo de una tarea ocupa unas 80 líneas como mucho**: el detalle va en el
  registro de decisiones y en el PR. *Origen:* auditoría de T-08 (decisión de Pedro, 2026-11-27).
- **Cada `/validar-spec` nueva revisa la especificación entera y siempre encuentra algo**: sin una
  regla de convergencia, el ciclo de validar y arreglar no acaba. En la 3.ª validación del H1, la
  ronda 2 dejó 2 bloqueantes que nacían de los arreglos de la propia validación, y se usó la vía b′:
  una revisión independiente (`revisor-spec`, contexto limpio) solo del diff de los arreglos de la
  ronda 2, en lugar de una cuarta validación. La regla estuvo desde el parche 3.1.1 en `/validar-spec`
  (`cierre.md`); desde el H2 la lleva el bucle, con vueltas de cambios y la revisión corta (T-07).
  *Origen:* 3.ª validación del H1 (decisión de Pedro, 2026-12-05). *Afecta a:* `/validar-spec`.

- **Los nombres de los proyectos anteriores no entran en el repo**: se citan como «el método v2»
  o «un proyecto anterior». El patrón de búsqueda no se guarda en el repo, porque haría fallar el
  propio grep. *Origen:* T-01 y T-03.
- **Un clon es para una sola tarea a la vez**: durante T-12, el clon pasó a `main` mientras esa
  sesión esperaba. Cada tarea en paralelo usa su `git worktree`, y antes de cada commit se comprueba
  la rama. *Origen:* T-12.
- **Que algo esté «hecho» en GitHub se comprueba por la API antes de seguir**: en T-12 el PR de
  prueba seguía abierto cuando ya se daba por fusionado. *Origen:* T-12.
- **En modo auto, Claude Code bloquea las acciones destructivas** (por ejemplo, `git reset --hard`)
  y pide autorización; es el comportamiento buscado. Las prohibiciones de
  `.claude/settings.json` son una segunda barrera; la primera es el ruleset. *Origen:* T-02.

- **Los casos de un test parametrizado no se construyen con el código que se prueba**: si ese código
  falla, el fichero entero deja de reunirse y el fallo no apunta a ningún test. Los datos van
  literales. *Origen:* T-15 (versiones incorrectas). *Afecta a:* todos los tests con casos
  parametrizados.
- **Un script de versiones incorrectas restaura cada fichero desde una copia en memoria, no con
  `git checkout`**: así no depende de lo que haya sin commit y no pide permiso. *Origen:* T-14 y
  T-15.

- **Un script de versiones incorrectas corre sin caché de bytecode** (`PYTHONDONTWRITEBYTECODE=1` y
  un `PYTHONPYCACHEPREFIX` vacío): Python da por válido un `.pyc` si coinciden la fecha en segundos y
  el tamaño de la fuente. Una versión que solo cambiaba dos líneas de orden se restauró en el mismo
  segundo, quedó su `.pyc` y la N3 falló con el código bien. *Origen:* T-18. *Afecta a:* toda tarea
  con versiones incorrectas.

- **Tras arreglar un fallo que salió de una prueba real, se repite el camino original entero, no solo
  el atajo con el que se comprobó el resto.** En T-20 el «Request changes» del PR de cierre lanzó
  un `workflow_dispatch` con el `GITHUB_TOKEN`; su actor, `github-actions[bot]`, no está en
  `allowed_bots` y la sesión de `corregir` murió antes de empezar. En T-18 solo se había lanzado
  ese dispatch a mano, con un actor humano, así que el tramo automático no corrió nunca entero. Si
  una prueba se salta un eslabón (un dispatch a mano, un token de otra cuenta, un evento
  simulado), el anexo lo dice y el eslabón queda pendiente de una ejecución real. *Origen:* T-20
  (demo del H1) y T-18. *Afecta a:* toda tarea con workflows de GitHub y a la demo de cada hito.

## Plugins y Claude Code

- **Mientras se desarrolla con la versión fija, `claude plugin update` no refresca el plugin**: se
  desinstala y se instala (`claude plugin uninstall menairos@menairos && claude plugin install
  menairos@menairos --scope user`). *Origen:* desarrollo del H1 (decisión de Pedro, 2026-12-05/06).
  *Afecta a:* las pruebas reales con el plugin y a quien desarrolla Menairos.
- **Durante una prueba real no se toca la copia de la que salen el plugin y la CLI**: la skill sale de
  `--plugin-dir`, y `uv run --project` ejecuta en cada orden el código que haya en ese momento. Lo
  que se vea se apunta fuera del repo y se corrige al acabar. *Origen:* T-25 (prueba real).
  *Afecta a:* T-26, T-27 y T-28.
- **Una skill que pide un fichero o un dato dice qué hacer si no existe**: sin la plantilla de PR,
  `/cerrar-hito` improvisó el cuerpo, y preguntó por un issue que no hacía falta. *Origen:* T-25
  (prueba real). *Afecta a:* las demás skills.
- **Una regla `ask` o `deny` mira el texto de la orden:** `Bash(menairos cierre * --aprobar)` no cubría
  `uv run menairos…` (que otra regla permitía) ni `… --json`, y `gh pr merge` prohibido no impide
  `gh api …/merge`. Cada regla se contrasta con todas las formas que usan las skills y las que
  permite `allow`, y aun así no es una frontera de seguridad. *Origen:* T-25 (documentación:
  `permissions`). *Afecta a:* las plantillas y los proyectos ya generados.
- **Un plugin de `--plugin-dir` reemplaza, sin avisar, a uno instalado con el mismo `name`**
  (`plugins/loading`, «Name conflicts»): no hay error ni carga doble, y `claude plugin list` sigue
  mostrando el instalado como habilitado. Para no dudar, la sesión de prueba lleva además
  `--settings '{"enabledPlugins":{"menairos@menairos":false}}'`, que solo vale para esa sesión; `--bare`
  no sirve, porque no ejecuta los hooks de un plugin cargado por flag. *Origen:* T-14 (documentación;
  el reemplazo no se comprobó con `plugin list` en la prueba real).
- **La salida que Bash enseña al modelo depende de cómo acabe la orden**: si va bien, unos 30 000
  caracteres (si hay más, los guarda en un fichero); si falla, unos 10 000, quitando el centro y sin
  fichero. Una orden que para da el motivo al principio y sin textos largos. *Origen:* T-19
  (documentación: `tools-reference`). *Afecta a:* T-22 y las órdenes que lee el modelo.
- **Una sesión con Remote Control corre en el portátil**: es local, aunque se siga desde otro
  dispositivo. La nube se reconoce por `CLAUDE_CODE_REMOTE=true`. *Origen:* T-19. *Afecta a:* T-22.
- **El entorno de la nube se guarda unos 7 días**: la CLI y el plugin nuevos no llegan hasta que se
  repite el script, y para eso basta con cambiarlo. *Origen:* T-22 (documentación:
  `cloud-environments`). *Afecta a:* T-24.
- **Al compactar, una skill conserva sus primeros 5 000 tokens**: las prohibiciones y cómo reanudar
  van al principio. *Origen:* T-22 (documentación: `skills`). *Afecta a:* las demás skills.
- **Una prueba de que algo para comprueba también por qué para**: la skill se detiene con un issue
  cerrado y también si falta la CLI. Y mira qué orden se ejecutó: en la primera prueba, la skill usó
  `uv run menairos` y no la CLI instalada. *Origen:* T-22. *Afecta a:* T-27.
- **La documentación de Claude Code puede contradecirse entre páginas**: cuando pasa, se prueba y
  se anota el resultado. *Origen:* T-04.
- **Una skill que imprime su origen (`${CLAUDE_PLUGIN_ROOT}`) distingue si se cargó como plugin o
  como copia en `.claude/skills/`**: en la copia, la variable sale sin sustituir. *Origen:* T-04.
- **En la nube, el `.claude/settings.json` del repo no instala plugins**: los instala el script de
  entorno. *Origen:* T-04.
- **La app de Claude para GitHub tiene que tener acceso de escritura al repo, o la nube no puede
  escribir**: la sesión lee y clona, pero la etiqueta `en-curso` y el push dan 403 («Claude doesn't
  have GitHub access…»), y `add_repo` con `access: push` no lo arregla si el repo ya está adjunto.
  Se instala la app con escritura en el repo (o se reconecta GitHub) y se repite. `/implementar`
  para en cuanto la primera escritura da 403. Desde T-14 es un paso manual no verificable de
  `menairos entorno` («App de Claude»), que `/preparar-entorno` enseña con los demás.
  *Origen:* T-24 (prueba en la nube de T-22). *Afecta a:* T-14, T-26 y todo lo que escribe en GitHub
  desde la nube.
- **Una GitHub App sin permisos no deja elegir repos al instalarla**: GitHub solo ofrece «Install on
  your personal account» (con lectura de recursos públicos); la elección aparece cuando la App tiene
  permisos. En H0 se instala en la cuenta, y T-26 revisa el acceso. *Origen:* T-14 (prueba real).
  *Afecta a:* T-26.
- **El script de la nube se pega con la plataforma en su segunda línea, y la red va en «Custom»**
  con la lista por defecto marcada y `releases.astral.sh` añadido (no «Limited»). Lo vio Pedro al
  pegarlo; el texto de `menairos entorno` lo sigue. *Origen:* T-14 (prueba real).
