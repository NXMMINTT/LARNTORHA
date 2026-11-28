import { expect, test } from "@playwright/test";

// English for the whole site (§00.3 phase 4): the TH/EN button on every page.

test("language: switch to English and back", async ({ page }) => {
  await page.goto("/login");
  await page.getByRole("button", { name: "Switch to English" }).click();
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(page.getByRole("button", { name: "Log in" })).toBeVisible();
  await page.goto("/");
  await expect(page.getByText("Someone checks in every day").first()).toBeVisible();
  await page.getByRole("button", { name: "เปลี่ยนเป็นภาษาไทย" }).click();
  await expect(page.locator("html")).toHaveAttribute("lang", "th");
  await expect(page.getByRole("link", { name: "เข้าสู่ระบบ" }).first()).toBeVisible();
});
