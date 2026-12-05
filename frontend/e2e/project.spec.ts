import { expect, test } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { join } from "node:path";
import { randomUUID } from "node:crypto";

// The smoke test needs a running stack and an approver key from .env (never committed).
const approverKey = process.env.P35_APPROVER_KEY ?? "";

test.skip(!approverKey, "Set P35_APPROVER_KEY to run the end-to-end smoke test.");

test("signs in, shows the queue, knowledge base and quiz", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("API key").fill(approverKey);
  await page.getByRole("button", { name: "Sign in" }).click();

  await expect(page.getByRole("heading", { name: "Approval queue" })).toBeVisible();
  const nav = page.getByRole("navigation", { name: "Primary" });
  for (const item of ["About this Project", "Code Explained", "Tools & Frameworks", "Term Glossary", "API Explorer", "Check My Understanding"]) {
    await expect(nav.getByRole("button", { name: item })).toBeVisible();
  }

  await nav.getByRole("button", { name: "Code Explained" }).click();
  await expect(page.locator("pre.code-block")).toContainText("def ");

  await nav.getByRole("button", { name: "API Explorer" }).click();
  await expect(page.locator(".api-list")).toContainText("/api/v1/actions/{approval_id}/approve");

  await nav.getByRole("button", { name: "Check My Understanding" }).click();
  await expect(page.getByRole("heading", { name: "Check My Understanding" })).toBeVisible();
});

test("a requester sees no approve control on any request", async ({ page }) => {
  const requesterKey = process.env.P35_REQUESTER_KEY ?? "";
  test.skip(!requesterKey, "Set P35_REQUESTER_KEY to run the requester-role check.");
  await page.goto("/");
  await page.getByLabel("API key").fill(requesterKey);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Approval queue" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Approve this payload" })).toHaveCount(0);
});

test("senior stop blocks an approved action until an audited explicit resume", async ({ page, request }) => {
  const seniorKey = process.env.P35_SENIOR_APPROVER_KEY;
  const requesterKey = process.env.P35_REQUESTER_KEY;
  if (!seniorKey || !requesterKey) throw new Error("Senior and requester keys are required for this scenario");
  const payload = { amount_cents: 150000, currency: "USD", to_account: "fixture-account" };
  const created = await request.post("/api/v1/actions", {
    headers: { "X-API-Key": requesterKey, "Idempotency-Key": randomUUID() },
    data: { purpose: "Verify emergency containment", action_type: "transfer_funds", payload },
  });
  expect(created.status()).toBe(201);
  const action = await created.json();
  expect((await request.post(`/api/v1/actions/${action.id}/approve`, {
    headers: { "X-API-Key": approverKey }, data: { payload_hash: action.payload_hash },
  })).status()).toBe(200);
  await page.goto("/");
  await page.getByLabel("API key").fill(seniorKey);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("button", { name: "Emergency Stop", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Execution enabled", exact: true })).toBeVisible();
  await page.getByLabel("Reason for stop or resume").fill("Contain the fixture incident");
  await page.getByRole("button", { name: "Activate emergency stop" }).click();
  await expect(page.getByRole("heading", { name: "Execution stopped", exact: true })).toBeVisible();
  const blocked = await request.post(`/api/v1/actions/${action.id}/execute`, {
    headers: { "X-API-Key": requesterKey }, data: { payload },
  });
  expect(blocked.status()).toBe(409);
  expect((await blocked.json()).error.code).toBe("EMERGENCY_STOP_ACTIVE");
  await expect(page.locator("table.audit")).toContainText("Contain the fixture incident");
  const screenshots = process.env.P35_SCREENSHOT_DIR || "docs/screenshots";
  mkdirSync(screenshots, { recursive: true });
  await page.screenshot({ path: join(screenshots, "emergency-stop.png"), fullPage: true });
  await page.getByLabel("Reason for stop or resume").fill("Fixture incident resolved");
  await page.getByRole("button", { name: "Resume execution" }).click();
  await expect(page.getByRole("heading", { name: "Execution enabled", exact: true })).toBeVisible();
  const done = await request.post(`/api/v1/actions/${action.id}/execute`, {
    headers: { "X-API-Key": requesterKey }, data: { payload },
  });
  expect(done.status()).toBe(200);
  expect((await done.json()).status).toBe("executed");
});
