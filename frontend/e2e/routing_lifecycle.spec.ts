import { expect, test } from "@playwright/test";

test("full AI Auto-Routing lifecycle end-to-end across UI, API, and DB", async ({
  page,
}) => {
  const uniqueSuffix = Date.now().toString().slice(-6);
  const customModelName = `pw-mini-${uniqueSuffix}`;

  // 1. Landing Overview Dashboard + Backend Readiness
  await page.goto("/");
  await expect(page.getByText("Overview Dashboard").first()).toBeVisible();
  await expect(page.getByText("ready")).toBeVisible();

  // 2. Model Registry: Create -> Edit -> Disable -> Enable
  await page.getByRole("button", { name: "Model Registry" }).click();
  await expect(
    page.getByRole("heading", { name: "Model Registry" })
  ).toBeVisible();

  await page.getByRole("button", { name: /\+ Register Model/i }).click();
  await page.getByLabel("Model Name").fill(customModelName);
  await page.getByLabel("Cost / 1M Tokens ($)").fill("0.12");
  await page.getByRole("button", { name: "Save Model" }).click();
  await expect(page.getByText(customModelName)).toBeVisible();

  const modelRow = page.locator("tr", { hasText: customModelName });
  await modelRow.getByRole("button", { name: "Edit" }).click();
  await page.getByLabel("Description").fill("E2E verified model");
  await page.getByRole("button", { name: "Update Model" }).click();
  await expect(modelRow.getByText("E2E verified model")).toBeVisible();

  await modelRow.getByRole("button", { name: "Disable" }).click();
  await expect(modelRow.getByText("disabled")).toBeVisible();
  await modelRow.getByRole("button", { name: "Enable" }).click();
  await expect(modelRow.getByText("enabled")).toBeVisible();

  // 3. Routing Playground: Healthy route with Shadow Routing -> Visual Trace Timeline
  await page.getByRole("button", { name: "Routing Playground" }).click();
  await page.getByLabel("User Query").fill("Translate good evening to German");
  await page.getByLabel("Primary router strategy").selectOption("hybrid");
  await page.getByLabel("Shadow router strategy").selectOption("rule_based");
  await page.getByLabel("Expected tier").selectOption("small");
  await page.getByRole("button", { name: /Route Query/i }).click();

  await expect(
    page.getByRole("button", { name: /Open Visual Trace Timeline/i })
  ).toBeVisible();

  // Trigger a fault-injected route so Fallback Analytics also has fresh E2E data
  await page.getByLabel("Fault injection").selectOption("timeout");
  await page.getByRole("button", { name: /Route Query/i }).click();
  await expect(page.getByText("fallback_triggered").first()).toBeVisible();

  // Open 7-stage Visual Trace Timeline from live backend trace
  await page.getByRole("button", { name: /Open Visual Trace Timeline/i }).click();
  await expect(page.getByText("1. Query")).toBeVisible();
  await expect(page.getByText("2. Features")).toBeVisible();
  await expect(page.getByText("3. Complexity Classification")).toBeVisible();
  await expect(page.getByText("4. Router Scoring")).toBeVisible();
  await expect(page.getByText("5. Selected Tier")).toBeVisible();
  await expect(page.getByText("6. Fallback")).toBeVisible();
  await expect(page.getByText("7. Result")).toBeVisible();

  // Exercise replay controls on the timeline
  const stepForward = page.getByRole("button", { name: /Next/i });
  if (await stepForward.isVisible().catch(() => false)) {
    await stepForward.click();
  }

  // 4. Shadow Routing Comparison Dashboard
  await page.getByRole("button", { name: "Shadow Routing" }).click();
  await expect(
    page.getByRole("heading", { name: "Shadow Routing Comparison" })
  ).toBeVisible();
  await expect(page.getByText(/Actual Route/i).first()).toBeVisible();
  await expect(page.getByText(/Shadow Route/i).first()).toBeVisible();

  // 5. Fallback Analytics Dashboard
  await page.getByRole("button", { name: "Fallback Analytics" }).click();
  await expect(
    page.getByRole("heading", { name: /Fallback & Recovery Analytics/i })
  ).toBeVisible();
  await expect(page.getByText("timeout").first()).toBeVisible();

  // 6. Routing Evaluation & Cost Analytics
  await page.getByRole("button", { name: "Routing Analytics" }).click();
  await expect(
    page.getByText(/Routing Evaluation & Cost Analytics/i)
  ).toBeVisible();
  await expect(page.getByText(/Overrouting/i).first()).toBeVisible();
  await expect(page.getByText(/Underrouting/i).first()).toBeVisible();

  // 7. Simulator Dashboard (Offline 100 Requests vs always_large_model)
  await page.getByRole("button", { name: "Simulator Dashboard" }).click();
  await page.getByLabel("Request Volume").selectOption("100");
  await page.getByRole("button", { name: /Run Offline Simulation/i }).click();
  await expect(page.getByText(/always_large_model/i).first()).toBeVisible();
  await expect(
    page.getByText(/Persisted Simulation Trace Sample/i)
  ).toBeVisible();

  // 8. Experiment Lab: RuleBased vs Scoring vs Hybrid + A/B Comparison
  await page.getByRole("button", { name: "Experiment Lab" }).click();
  for (const strat of ["rule_based", "scoring", "hybrid"] as const) {
    await page.getByLabel("Experiment Name").fill(`E2E ${strat} ${uniqueSuffix}`);
    await page.getByLabel("Strategy").selectOption(strat);
    await page.getByRole("button", { name: /Run Experiment/i }).click();
    await expect(
      page.getByRole("cell", { name: `E2E ${strat} ${uniqueSuffix}` }).first()
    ).toBeVisible();
  }

  await page.getByRole("button", { name: "Compare" }).click();
  await expect(page.getByText("Accuracy Delta", { exact: true })).toBeVisible();
  await expect(page.getByText("Cost Delta", { exact: true })).toBeVisible();
  await expect(page.getByText("Latency Delta", { exact: true })).toBeVisible();

  // 9. Return to Overview Dashboard to verify live aggregated totals
  await page.getByRole("button", { name: "Overview Dashboard" }).click();
  await expect(page.getByText("Overview Dashboard").first()).toBeVisible();
  await expect(page.getByText("Cost Savings").first()).toBeVisible();
});
