# Reglas de contenido de la especificación

Las lee `/crear-spec` antes de redactar. Son las que usa también el revisor de `/validar-spec`, para
que quien redacta y quien revisa pidan lo mismo.

## Reglas de contenido

Son las mismas para quien redacta la especificación, quien la revisa y quien la arregla:

1. **Nivel de detalle.** La especificación dice qué debe pasar; el cómo lo decide quien implementa. Lo
   que ve el usuario, los contratos y las invariantes van en `producto.md` y `diseno.md`; lo que
   comparten las tareas, en `hito-N.md`; lo comprobable, en los criterios; los nombres internos, en
   ningún sitio.
2. **Bloqueante, solo en cuatro casos:** B1, con lo escrito no se puede hacer bien; B2, saldría otro
   producto; B3, se pierden datos o se abre un riesgo de seguridad; B4, un criterio es imposible o
   contradictorio.
3. **Mejoras:** solo las que cuestan una frase o un criterio y evitan un fallo probable, y cinco
   aceptadas por vuelta como mucho.
4. **Tabla de estados** para todo lo que tenga dos estados o más: estado × evento → qué pasa y a qué
   estado va, sin celdas vacías.
5. **Tarea «grande»:** más de 8 criterios o más de una pieza con estados nueva. Si el revisor la marca
   dos vueltas seguidas, se parte.

## Cómo las aplicas al redactar

- **Qué, no cómo.** Escribe lo que el usuario ve o lo que se puede comprobar. Si una frase dice cómo
  se programa algo, quítala o conviértela en un criterio. Sin nombres internos (funciones, clases,
  ficheros de código).
- **Cada cosa en su sitio.** Lo que el usuario ve, en `producto.md`; los contratos y las invariantes,
  en `diseno.md`; lo que comparten varias tareas, en `hito-N.md`; lo que se comprueba, en los
  criterios de cada tarea.
- **Tabla de estados** (filas: estados; columnas: eventos; cada celda, qué pasa y el estado al que
  va). La primera cabecera empieza por «Estado» y ninguna celda queda vacía:

  ```text
  | Estado | Se envía | Se cancela |
  | --- | --- | --- |
  | Borrador | Se guarda; pasa a Enviado | No pasa nada; sigue en Borrador |
  | Enviado | Se ignora; sigue en Enviado | Se anula; pasa a Cancelado |
  | Cancelado | Se ignora; sigue en Cancelado | Se ignora; sigue en Cancelado |
  ```

- **Tareas.** Una tarea con más de 8 criterios, o con más de una pieza con estados nueva, es
  «grande»: pártela antes de que el revisor la marque.
- **Si el revisor te devuelve un bloqueante**, tiene que decir su caso (B1 a B4). Si no lo dice, o no
  encaja en ninguno, es una mejora.
