# Volver atrás en /crear-spec

Se lee solo cuando Pedro cambia una decisión de una fase ya cerrada (lo pide `SKILL.md`).

Si Pedro cambia una decisión de una fase ya cerrada: `menairos spec fase reabrir N --motivo "…"`. Solo
se reabre esa fase; las posteriores que dependen de ella (cambiar el stack toca la arquitectura, los
entornos, los hitos y las tareas) quedan «a revisar», y `menairos spec validar` lo avisa con A05.
Haz commit (`git add -A` y `git commit -m "docs: reabre la fase N"`), rehaz la fase y sigue como
siempre: al llegar a cada una «a revisar», revísala con Pedro antes de cerrarla otra vez.
