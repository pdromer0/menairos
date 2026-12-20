# Volver atrás en /crear-spec

Se lee solo cuando Pedro cambia una decisión de una fase ya cerrada (lo pide `SKILL.md`).

Si Pedro cambia una decisión de una fase ya cerrada: `menairos spec fase reabrir N --motivo "…"`. Solo
se reabre esa fase; las posteriores que dependen de ella (cambiar el stack toca la arquitectura, los
entornos, los hitos y las tareas) quedan «a revisar», y `menairos spec validar` lo avisa con A05. En
un hito con cambios como diff (`cambios` de `spec estado --json` no es null), las fases de la 1 a la 6 solo
quedan «a revisar» si el diff toca sus secciones, y lo que cambie en `producto.md` o `diseno.md` va en ese
fichero, no en ellos (`siguiente.md`, «Cambios como diff»).
Haz commit (`git add -A` y `git commit -m "docs: reabre la fase N"`), rehaz la fase y sigue como
siempre: al llegar a cada una «a revisar», revísala con Pedro antes de cerrarla otra vez.
