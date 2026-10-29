import { expect, test } from "@playwright/test";

test("draws the root view, and follows a change made elsewhere", async ({ page, request }) => {
  await page.goto("/");
  const scene = page.locator("svg.scene");
  await expect(scene).toBeVisible();
  await expect(scene.locator("g.box text", { hasText: "quakelog" })).toBeVisible();

  // The labels are drawn in the bundled font, at the size the core measured.
  const font = await scene
    .locator("g.box text")
    .first()
    .evaluate((text) => getComputedStyle(text).fontFamily);
  expect(font).toContain("IBM Plex Sans");

  // A change made through the API, not by this page, is drawn within a second or so.
  const name = `made_in_${test.info().project.name}`;
  const made = await request.post("/api/v0/create", {
    data: { record_type: "element", fields: { name } },
  });
  expect(made.status()).toBe(200);
  await expect(scene.locator("g.box text", { hasText: name })).toBeVisible({ timeout: 3000 });
});

test("labels fit the boxes the core sized for them", async ({ page }) => {
  await page.goto("/");
  const boxes = page.locator("svg.scene g.box:not(.frame)");
  await expect(boxes.first()).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  for (const box of await boxes.all()) {
    const [label, rect] = await Promise.all([
      box.locator("text").boundingBox(),
      box.locator("rect").boundingBox(),
    ]);
    expect(label).not.toBeNull();
    expect(rect).not.toBeNull();
    if (label === null || rect === null) continue;
    expect(label.x + label.width).toBeLessThanOrEqual(rect.x + rect.width);
  }
});
