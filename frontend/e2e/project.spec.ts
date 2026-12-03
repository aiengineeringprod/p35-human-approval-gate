import { expect, test } from "@playwright/test";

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
