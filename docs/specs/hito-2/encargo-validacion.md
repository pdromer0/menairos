# Encargo de la validación del hito 2

> Constancia de lo que se añadió al encargo estándar de `menairos spec revision`. No es parte de la
> especificación y no se le pasa al revisor. Lo que se decidió, en «Decisiones de Pedro» de `../hito-2.md`.

## V1, rondas 1 y 2

```text
Reglas de Pedro para esta revisión. Si no coinciden con las instrucciones generales, valen estas:
1. Nivel de detalle: la especificación dice qué debe pasar; el cómo lo decide quien implementa. No pidas
   nombres internos, métodos auxiliares ni cómo se prueba algo por dentro.
2. Bloqueante, solo en cuatro casos: B1, con lo escrito no se puede hacer bien (falta un contrato o una
   regla visible); B2, saldría otro producto (contradice producto.md o el alcance); B3, se pierden datos o
   se abre un riesgo de seguridad; B4, un criterio es imposible o contradictorio. Lo demás es mejora.
3. Mejora: solo si cuesta una frase o un criterio y evita un fallo probable.
4. Tablas de estados: todo lo que tenga dos estados o más lleva una tabla de estado por evento, sin celdas
   vacías. Di cuál falta o qué celda no cuadra.
5. Tarea grande: más de 8 criterios o más de una pieza con estados nueva. Dilo si alguna lo es.
6. Ids: cada hallazgo conserva su «**R-01**» y su problema empieza, justo después de la raya, por el mismo
   número con el prefijo de esta validación entre corchetes: «— [V1-R-01] qué pasa». En un bloqueante, el
   caso va detrás: «— [V1-R-01] (B1) qué pasa».
```

## V2, ronda 1

El mismo bloque, con `V2-` en lugar de `V1-`.

## V2, ronda 2: solo el diff de los arreglos

El bloque de la ronda 1 de la V2 y, detrás, este texto con el diff del commit de los arreglos:

```text
Alcance de esta ronda: revisa solo los cambios del diff de abajo, hechos para arreglar los hallazgos de la
ronda 1. Comprueba que cada uno queda resuelto y que los cambios no rompen nada ni contradicen «Decisiones de
Pedro». Devuelve solo hallazgos que nazcan de esos cambios o de un hallazgo de la ronda 1 sin resolver. Los
documentos son el contexto para entender el diff: no los revises enteros otra vez.
```
