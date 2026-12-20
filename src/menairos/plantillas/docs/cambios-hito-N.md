# Cambios del hito {{hito.numero}}

> Lo que cambia en `docs/producto.md` y `docs/diseno.md` al especificar el hito {{hito.numero}}.
> Hasta que se fusiona, manda sobre esos documentos. `menairos spec aprobar` lo fusiona todo o
> nada, y lo fusionado se queda aquí como historial.

<!--
Un cambio por sección «## C<n> · Añadido», «## C<n> · Modificado» o «## C<n> · Quitado»,
numerados desde C1 y sin repetir. Cada uno lleva:

- **Sección:** el documento y el ancla de la sección de destino (`docs/diseno.md#datos`). En un
  añadido es el ancla de su encabezado nuevo, que todavía no existe.
- **Estado:** «propuesto» al escribirlo. «fusionado» lo pone `menairos spec aprobar`, y un
  cambio fusionado ya no se edita: lo que cambie después es otro cambio.
- **Dentro de:** solo en un añadido, y si hace falta: la sección al final de la cual va. Sin él,
  va al final del documento.
- **Antes:** en un modificado y en un quitado, la sección tal como está ahora, con su
  encabezado, en un bloque de código. Si la sección cambia entretanto, el cambio queda en
  conflicto y no se aprueba hasta que su «Antes» se pone al día.
- **Después:** en un añadido y en un modificado, la sección nueva, con su encabezado, en un
  bloque de código.

~~~~text
## C1 · Modificado

- **Sección:** `docs/diseno.md#datos`
- **Estado:** propuesto

**Antes:**

```markdown
## Datos

Lo que dice hoy.
```

**Después:**

```markdown
## Datos

Lo que dirá.
```
~~~~
-->
