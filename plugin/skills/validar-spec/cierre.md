# `/validar-spec`: cierre de la ronda 2 con una revisión corta

Lo lees desde «Segunda ronda» de `SKILL.md`, cuando la ronda 2 deja bloqueantes. Aquí cambia solo lo
que dice este texto: las reglas de «Siempre» siguen valiendo. `N` es el hito.

## Cuándo vale

Todas, y si falta una se vuelve a `/crear-spec`, como siempre (Pedro borra el informe cuando esté
rehecho):

1. La ronda 2 deja **3 bloqueantes o menos sin descartar** (los `descartado` no cuentan).
2. **Ninguno cambia el alcance ni contradice una decisión de Pedro** (las de «Decisiones de Pedro» de
   `hito-N.md`). Di, por cada bloqueante, qué arreglo propones y si crees que choca con algo,
   citando la decisión; lo confirma Pedro.
3. Pedro da su **OK a esta vía**, tras ver los bloqueantes y los arreglos propuestos.

## Pasos

1. Aplica **solo** los arreglos de esos bloqueantes y haz un commit **solo de ellos**:
   `docs: arregla los bloqueantes de la ronda 2 del hito N`. Los bloqueantes siguen `abierto` a
   propósito: `menairos spec validar` da E15 hasta el paso 6, y es lo esperado.
2. Escribe los cambios en un fichero **fuera del repo** (la carpeta temporal de la sesión o `/tmp`)
   con `git diff --output=FICHERO HEAD~1 HEAD`. No lo copies a mano. Si esa orden o la lectura del
   fichero por el revisor pide un permiso, dile a Pedro qué fichero es y para qué antes de lanzar
   la revisión, y espera su OK. Un diff vacío: dilo y para.
3. Lanza el subagente `menairos:revisor-spec` (siempre Claude, aunque `revisores.spec` sea `codex`: la
   CLI no prepara esta revisión) con el **encargo de abajo, literal**. Solo sustituyes `N`, la raíz,
   la ruta del diff y `R-NN` (el siguiente al último id del informe). Nada más: ni la conversación, ni
   tu opinión, ni indicaciones sobre qué mirar o callar.
4. Escribe su respuesta, tal cual, en otro fichero fuera del repo y enséñasela a Pedro. **No la
   guardes** con `menairos spec revision guardar` (la CLI no admite una tercera revisión) ni la
   edites. Se hace **una sola vez**: no se repite tras otro arreglo.
5. **Si hay algún bloqueante** (`## Bloqueantes` distinta de `Ninguno.`): los de la ronda 2 siguen
   `abierto`, se vuelve a `/crear-spec` y no apruebas ni publicas. Lo que traiga en otras
   secciones, dilo a Pedro sin aplicarlo. Deja constancia en `## Decisiones de Pedro` de `hito-N.md`
   (la revisión de cierre encontró bloqueantes, con sus ids) y haz un commit:
   `docs: la revisión de cierre del hito N encontró bloqueantes`. Así la tabla de reanudar ya no
   te manda al paso 2 y la revisión no se repite.
6. **Si sale limpia** (`## Bloqueantes` es `Ninguno.`): solo ahora los bloqueantes de la ronda 2
   pasan a `resuelto` en `docs/specs/revision-hito-N.md`. Apunta en `## Decisiones de Pedro` de
   `hito-N.md` un punto: los ids, que Pedro dio su OK a cerrar la ronda 2 con una revisión corta y
   que la revisión salió limpia. Commit: `docs: cierre de la ronda 2 del hito N`. Sigue con el resto
   de hallazgos de la ronda 2 como en «Aplicar los hallazgos».

Si se corta la sesión entre los pasos 1 y 4, el último commit es el del paso 1 y los bloqueantes
siguen `abierto`: retoma en el paso 2.

## Encargo

```
Revisa la especificación del hito N, ronda 2, revisión de cierre.
Raíz del proyecto: RAIZ
Documentos (lee solo estos, enteros):
- RUTA_DIFF (los cambios hechos para arreglar los bloqueantes de la ronda 2, en formato diff)
- docs/specs/revision-hito-N.md (las rondas 1 y 2)
- docs/producto.md
- docs/diseno.md
- docs/hitos.md
- docs/specs/hito-N.md
- docs/specs/hito-N.tareas.yaml
- docs/abiertas.md
Los bloqueantes de la ronda 2 siguen «abierto» a propósito, hasta que esta revisión salga limpia.
Mira solo esos cambios. Para cada bloqueante de la ronda 2, comprueba que el diff lo resuelve; después, que no
rompe nada ni contradice «Decisiones de Pedro». Devuelve solo bloqueantes nuevos o sin resolver; las otras tres
secciones, «Ninguno.». Empieza los ids en R-NN.
```
