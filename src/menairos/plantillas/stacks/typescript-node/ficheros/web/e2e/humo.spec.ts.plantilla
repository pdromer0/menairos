import { expect, test } from "@playwright/test";
import { captura } from "./captura";

test("la página saluda", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading")).toHaveText("Hola, web");
  await captura(page, "inicio");
});
