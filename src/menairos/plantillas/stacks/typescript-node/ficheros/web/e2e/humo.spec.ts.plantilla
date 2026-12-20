import { expect, test } from "@playwright/test";

test("la página saluda", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading")).toHaveText("Hola, web");
});
