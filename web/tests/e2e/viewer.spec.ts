import { expect, test, type Page } from "@playwright/test";

const scene = (page: Page) => page.locator("svg.scene");
const box = (page: Page, label: string) =>
  scene(page).locator("g.box", { has: page.locator("text.label", { hasText: new RegExp(`^${label}$`) }) });

async function mode(page: Page): Promise<string | null> {
  return scene(page).getAttribute("data-mode");
}

test("draws the root view, and follows a change made elsewhere", async ({ page, request }) => {
  await page.goto("/");
  await expect(box(page, "quakelog")).toBeVisible();
  await expect(page).toHaveURL(/#\/view\/V-/); // the root view, named in the URL

  const font = await box(page, "quakelog")
    .locator("text.label")
    .evaluate((text) => getComputedStyle(text).fontFamily);
  expect(font).toContain("IBM Plex Sans");

  // A change made through the API, not by this page, is drawn within a second or so.
  const name = `made_in_${test.info().project.name}`;
  const made = await request.post("/api/v0/create", {
    data: { record_type: "element", fields: { name } },
  });
  expect(made.status()).toBe(200);
  await expect(box(page, name)).toBeVisible({ timeout: 3000 });
});

test("enters elements, switches modes, and goes back", async ({ page }) => {
  await page.goto("/");
  await box(page, "quakelog").dblclick();
  await expect(scene(page)).toHaveAttribute("data-mode", "centered");
  await expect(page.locator("nav .crumb")).toHaveText(["root", "quakelog"]);
  await expect(box(page, "sync")).toBeVisible();

  // Select, then enter with the keyboard.
  await box(page, "sync").click();
  await expect(box(page, "sync")).toHaveClass(/selected/);
  await expect(page).toHaveURL(/select=E-/);
  await page.keyboard.press("f");
  await expect(scene(page)).toHaveAttribute("data-mode", "focused");
  await page.keyboard.press("f");
  await expect(scene(page)).toHaveAttribute("data-mode", "centered");

  // Back through the history: the mode, then the root view.
  await page.keyboard.press("Backspace");
  await expect(scene(page)).toHaveAttribute("data-mode", "focused");
  await page.goBack();
  await page.goBack();
  await expect(page.locator("nav .crumb")).toHaveText(["root"]);
  expect(await mode(page)).toBe("focused");

  // The crumb leads back in, and `u` goes up.
  await box(page, "quakelog").dblclick();
  await expect(page.locator("nav .crumb")).toHaveText(["root", "quakelog"]);
  await page.keyboard.press("u");
  await expect(page.locator("nav .crumb")).toHaveText(["root"]);
});

test("a link opens the place it names", async ({ page }) => {
  await page.goto("/");
  await box(page, "quakelog").dblclick();
  await expect(box(page, "sync")).toBeVisible();
  await page.keyboard.press("f");
  await expect(scene(page)).toHaveAttribute("data-mode", "focused");
  const url = page.url();
  const other = await page.context().newPage();
  await other.goto(url);
  await expect(scene(other)).toHaveAttribute("data-mode", "focused");
  await expect(box(other, "sync")).toBeVisible();
  await other.goto("/#/view/V-00000000");
  await expect(other.getByRole("alert")).toContainText("V-00000000");
});

test("labels fit the boxes the core sized for them", async ({ page }) => {
  await page.goto("/");
  await box(page, "quakelog").dblclick();
  await expect(box(page, "sync")).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  for (const each of await scene(page).locator("g.box:not(.frame)").all()) {
    const [label, rect] = await Promise.all([
      each.locator("text.label").boundingBox(),
      each.locator("rect.hit").boundingBox(),
    ]);
    if (label === null || rect === null) throw new Error("a box without its label or border");
    expect(label.x + label.width).toBeLessThanOrEqual(rect.x + rect.width);
  }
});

test("pans and zooms continuously, and keeps the drawing on screen", async ({ page }) => {
  await page.goto("/");
  await expect(box(page, "quakelog")).toBeVisible();
  const layer = scene(page).locator(":scope > g").first();
  const numbers = async () =>
    ((await layer.getAttribute("transform")) ?? "").match(/-?[\d.]+/g)?.map(Number) ?? [];
  const [, , fitted] = await numbers();

  // The wheel zooms about the pointer.
  const area = await scene(page).boundingBox();
  if (area === null) throw new Error("no scene");
  await page.mouse.move(area.x + area.width / 2, area.y + area.height / 2);
  await page.mouse.wheel(0, -300);
  await expect.poll(async () => (await numbers())[2]).toBeGreaterThan(fitted ?? 0);

  // Holding a key zooms for as long as it is held.
  const [, , zoomed] = await numbers();
  await page.keyboard.down("-");
  await page.waitForTimeout(400);
  await page.keyboard.up("-");
  await expect.poll(async () => (await numbers())[2]).toBeLessThan((zoomed ?? 0) * 0.8);

  // Dragging pans, but never takes the drawing off screen.
  await page.mouse.move(area.x + 20, area.y + 20);
  await page.mouse.down();
  await page.mouse.move(area.x + area.width - 5, area.y + area.height - 5, { steps: 20 });
  await page.mouse.move(area.x + area.width * 3, area.y + area.height * 3, { steps: 5 });
  await page.mouse.up();
  const drawing = await scene(page).locator(":scope > g").first().boundingBox();
  if (drawing === null) throw new Error("no drawing");
  expect(drawing.x).toBeLessThan(area.x + area.width);
  expect(drawing.y).toBeLessThan(area.y + area.height);

  // Fit animates back to where it started.
  await page.keyboard.press("0");
  await expect.poll(async () => (await numbers())[2]).toBeCloseTo(fitted ?? 0);
});

test("Escape clears the selection, then goes up", async ({ page }) => {
  await page.goto("/");
  await box(page, "quakelog").dblclick();
  await expect(page.locator("nav .crumb")).toHaveText(["root", "quakelog"]);
  await box(page, "sync").click();
  await page.keyboard.press("Escape");
  await expect(page).not.toHaveURL(/select=/);
  await expect(page.locator("nav .crumb")).toHaveText(["root", "quakelog"]);
  await page.keyboard.press("Escape");
  await expect(page.locator("nav .crumb")).toHaveText(["root"]);
});
