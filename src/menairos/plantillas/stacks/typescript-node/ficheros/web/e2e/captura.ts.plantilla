import { join } from "node:path";
import type { Page } from "@playwright/test";

// Las capturas del informe de cierre del hito. Solo se hacen si MENAIROS_CAPTURAS dice una carpeta,
// y eso lo pone `menairos informe N --capturas`, una vez, al cerrar: la N3 y el CI no hacen ninguna.
// Acaban en el repo, que puede ser público: captura solo pantallas con datos de prueba.
const NOMBRE = /^[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?$/;

/** Guarda lo que se ve en `page` como `<nombre>.png`, si se están haciendo capturas. */
export async function captura(page: Page, nombre: string): Promise<void> {
  if (!NOMBRE.test(nombre)) {
    throw new Error(`captura: «${nombre}» no vale: minúsculas, dígitos y guiones, hasta 40`);
  }
  const carpeta = process.env.MENAIROS_CAPTURAS;
  if (!carpeta) {
    return;
  }
  await page.screenshot({
    path: join(carpeta, `${nombre}.png`),
    animations: "disabled",
    caret: "hide",
  });
}
