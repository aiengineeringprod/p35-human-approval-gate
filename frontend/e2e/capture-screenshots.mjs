// Captures the README screenshots from the running stack. Run with node (not npx):
//   P35_BASE_URL=http://127.0.0.1:5235 P35_APPROVER_KEY=... P35_REQUESTER_KEY=... \
//     node e2e/capture-screenshots.mjs
import { mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const here = dirname(fileURLToPath(import.meta.url));
const out = resolve(here, "../../docs/screenshots");
const base = process.env.P35_BASE_URL || "http://127.0.0.1:5235";
const approverKey = process.env.P35_APPROVER_KEY;
const requesterKey = process.env.P35_REQUESTER_KEY;
if (!approverKey || !requesterKey) throw new Error("Set P35_APPROVER_KEY and P35_REQUESTER_KEY");
mkdirSync(out, { recursive: true });

const browser = await chromium.launch();
const shots = [];
async function signIn(page, key) {
  await page.goto(base);
  await page.getByLabel("API key").fill(key);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("heading", { name: "Approval queue" }).waitFor({ timeout: 10000 }).catch(async () => {
    await page.getByRole("heading", { name: "Submit an agent action" }).waitFor({ timeout: 5000 });
  });
}
async function shot(page, name, full = true) {
  await page.waitForTimeout(700);
  await page.screenshot({ path: `${out}/${name}.png`, fullPage: full });
  shots.push(name);
}

// Desktop: approver view, first expanded card.
const desktop = await browser.newContext({ viewport: { width: 1440, height: 1000 }, reducedMotion: "reduce" });
const page = await desktop.newPage();
await page.goto(base);
await shot(page, "sign-in", false);
await signIn(page, approverKey);
await page.locator(".queue-head").filter({ hasText: "Pay vendor invoice 4411" }).first().click();
await shot(page, "approval-queue");
await page.locator(".queue-head").filter({ hasText: "delete_records" }).first().click();
await shot(page, "approval-queue-critical");
await page.getByRole("button", { name: "Audit Trail" }).click();
await page.locator("select").last().selectOption({ index: 1 }).catch(() => undefined);
await shot(page, "audit-trail");
await page.getByRole("button", { name: "Code Explained" }).click();
await page.locator("pre.code-block").waitFor();
await shot(page, "code-explained", false);
await page.getByRole("button", { name: "About this Project" }).click();
await shot(page, "knowledge-about");
await page.getByRole("button", { name: "API Explorer" }).click();
await shot(page, "api-explorer");
await page.getByRole("button", { name: "Check My Understanding" }).click();
await shot(page, "check-my-understanding", false);

// Requester view: submit an action, see the proposal and the requester-only controls.
const requester = await browser.newContext({ viewport: { width: 1440, height: 1000 }, reducedMotion: "reduce" });
const rp = await requester.newPage();
await signIn(rp, requesterKey);
await rp.getByRole("button", { name: "Submit Action" }).click();
await rp.getByRole("button", { name: "Propose action" }).click();
await rp.getByRole("button", { name: "Submit to the gate" }).waitFor({ timeout: 8000 });
await shot(rp, "submit-action", false);

// Phone width for the responsive check.
const phone = await browser.newContext({ viewport: { width: 390, height: 844 }, reducedMotion: "reduce", isMobile: true });
const mp = await phone.newPage();
await signIn(mp, approverKey);
await shot(mp, "mobile-approval-queue", false);

await browser.close();
console.log(`captured ${shots.length} screenshots: ${shots.join(", ")}`);
