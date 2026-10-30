// The budgets of ADR 0024 §9, in Chromium with its CPU throttled four times.
import { expect, test, type Page } from "@playwright/test";
import { SYNTHETIC } from "../../playwright.config";

test.skip(({ browserName }) => browserName !== "chromium", "CPU throttling is Chromium's");

test.beforeEach(async ({ page }) => {
  const client = await page.context().newCDPSession(page);
  await client.send("Emulation.setCPUThrottlingRate", { rate: 4 });
  // When the first box appears, from the start of navigation.
  await page.addInitScript(() => {
    new MutationObserver((_, observer) => {
      if (document.querySelector("svg.scene g.box")) {
        (window as unknown as { firstScene: number }).firstScene = performance.now();
        observer.disconnect();
      }
    }).observe(document, { childList: true, subtree: true });
  });
});

test("the first scene is drawn within a second", async ({ page }) => {
  await page.goto("/");
  await page.locator("svg.scene g.box").first().waitFor();
  const first = await page.evaluate(() => (window as unknown as { firstScene: number }).firstScene);
  console.log(`first scene: ${Math.round(first)} ms`);
  expect(first).toBeLessThan(1000);
});

/** Frames a second, counted over two seconds. */
async function framesPerSecond(page: Page): Promise<number> {
  return page.evaluate(
    () =>
      new Promise<number>((resolve) => {
        const times: number[] = [];
        const frame = (time: number) => {
          times.push(time);
          if (time - (times[0] ?? time) < 2000) requestAnimationFrame(frame);
          else resolve(((times.length - 1) * 1000) / ((times.at(-1) ?? 0) - (times[0] ?? 0)));
        };
        requestAnimationFrame(frame);
      }),
  );
}

test("panning 300 elements runs at 30 frames a second", async ({ page }) => {
  test.setTimeout(120_000);
  await page.goto(`http://localhost:${SYNTHETIC}/`);
  await expect(page.locator("svg.scene g.box")).toHaveCount(300, { timeout: 60_000 });
  // Panning: an arrow key held down moves the view every frame.
  await page.keyboard.down("ArrowRight");
  const panning = await framesPerSecond(page);
  await page.keyboard.up("ArrowRight");
  console.log(`panning 300 elements: ${panning.toFixed(1)} frames a second`);
  expect(panning).toBeGreaterThanOrEqual(30);
  // Zooming redraws at every scale; measured, not budgeted.
  await page.keyboard.down("-");
  const zooming = await framesPerSecond(page);
  await page.keyboard.up("-");
  console.log(`zooming 300 elements: ${zooming.toFixed(1)} frames a second`);
});
