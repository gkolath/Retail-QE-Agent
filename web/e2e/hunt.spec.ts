import { expect, test, type Page } from "@playwright/test";

const shots = process.env.SHOTS ?? "test-results/shots";
const shot = (page: Page, name: string, fullPage = false) =>
  page.screenshot({ path: `${shots}/${test.info().project.name}-${name}.png`, fullPage });
const noSideScroll = async (page: Page) =>
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
const choose = (page: Page, text: string) => page.locator(".segments label", { hasText: text }).click();

let problems: string[] = [];
test.beforeEach(({ page, baseURL }) => {
  problems = [];
  page.on("pageerror", (e) => problems.push(e.message));
  page.on("console", (m) => { if (m.type() === "error") problems.push(m.text()); });
  page.on("request", (r) => { if (!r.url().startsWith(baseURL!) && !r.url().startsWith("data:")) problems.push(`external: ${r.url()}`); });
});
test.afterEach(() => expect(problems).toEqual([]));

test("one click runs a hunt, survives a refresh and ends in a report", async ({ page }) => {
  await page.goto("/");
  await noSideScroll(page);
  await shot(page, "1-launch");
  await page.getByRole("button", { name: "Launch" }).click();
  await expect(page).toHaveURL(/\/hunt\//);
  await expect(page.locator(".found li").first()).toBeVisible({ timeout: 60_000 });
  await noSideScroll(page);
  await shot(page, "2-live");

  const before = await page.locator(".ticks button").count();
  await page.reload();
  await expect.poll(() => page.locator(".ticks button").count()).toBeGreaterThanOrEqual(before);

  const reveal = page.getByRole("button", { name: "Reveal hidden bugs" });
  await expect(reveal).toBeVisible({ timeout: 120_000 });
  await noSideScroll(page);
  await shot(page, "3-verdict", true);
  await reveal.click();
  for (const name of [/^Found/, /^Missed/, /^False alarms/]) await expect(page.getByRole("heading", { level: 3, name })).toBeVisible();
  await page.locator(".bug summary").first().click();
  await expect(page.locator(".replay pre")).toContainText("retail-qe store --defects");
  await noSideScroll(page);
  await shot(page, "4-reveal-and-bug", true);
  const [file] = await Promise.all([page.waitForEvent("download"), page.getByRole("link", { name: "Download report" }).click()]);
  expect(file.suggestedFilename()).toMatch(/\.html$/);
});

test("choose, probe detail, stop, history and compare", async ({ page }) => {
  await page.goto("/");
  await choose(page, "Quick");
  await choose(page, "Choose");
  await page.getByLabel(/charged twice/).first().check();
  await shot(page, "5-choose", true);
  await choose(page, "Full speed");
  await page.getByRole("button", { name: "Launch" }).click();
  await expect(page.getByRole("heading", { name: "Rating by area" })).toBeVisible({ timeout: 60_000 });

  await page.getByRole("link", { name: "New hunt" }).click();
  await choose(page, "Clean");
  await page.getByRole("button", { name: "Launch" }).click();
  await page.locator(".ticks button").first().click({ timeout: 30_000 });
  await expect(page.getByRole("dialog")).toBeVisible();
  await shot(page, "6-probe");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toBeHidden();
  await page.getByRole("button", { name: "Stop hunt" }).click();
  await expect(page.getByRole("heading", { name: /stopped early/ })).toBeVisible({ timeout: 10_000 });

  await page.getByRole("link", { name: "History" }).click();
  await page.getByRole("checkbox").nth(0).check();
  await page.getByRole("checkbox").nth(1).check();
  await noSideScroll(page);
  await shot(page, "7-history");
  await page.getByRole("button", { name: "Compare these two" }).click();
  await expect(page.getByRole("heading", { name: /^No longer found/ })).toBeVisible();
  await noSideScroll(page);
  await shot(page, "8-compare");
});
