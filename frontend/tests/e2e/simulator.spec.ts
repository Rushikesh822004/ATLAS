import { test, expect } from '@playwright/test';

test.describe('Module 04: Counterfactual Simulation React SPA Integration', () => {
  test.beforeEach(async ({ page }) => {
    // 1. Authenticate as Admin
    await page.goto('/login');
    await page.fill('input[type="email"]', 'admin@atlas.local');
    await page.fill('input[type="password"]', 'Admin12345!');
    await page.click('button[type="submit"]');
    await page.waitForURL('**/dashboard');
  });

  test('Navigates to /simulator via sidebar, displays disclosures and form controls', async ({ page }) => {
    // Navigate via sidebar link
    const sidebarLink = page.locator('nav a', { hasText: 'Scenario Simulator' });
    await expect(sidebarLink).toBeVisible();
    await sidebarLink.click();
    await page.waitForURL('**/simulator');

    // Verify Page Title & Module Badge
    await expect(page.locator('h1')).toContainText('Counterfactual Scenario Simulator');
    await expect(page.locator('text=Module 04')).toBeVisible();

    // Verify Calculation Disclosures Banner
    const banner = page.locator('[data-testid="simulation-disclosure-banner"]');
    await expect(banner).toBeVisible();
    await expect(banner).toContainText('Static Pricing Basis');
    await expect(banner).toContainText('Heuristic Resilience Score');
    await expect(banner).toContainText('Simulation Boundary');

    // Verify Configuration Form Controls
    await expect(page.locator('[data-testid="input-scenario-name"]')).toBeVisible();
    await expect(page.locator('[data-testid="select-baseline-type"]')).toBeVisible();
    await expect(page.locator('[data-testid="input-baseline-count"]')).toBeVisible();
    await expect(page.locator('[data-testid="select-alt-type"]')).toBeVisible();
    await expect(page.locator('[data-testid="input-alt-count"]')).toBeVisible();
    await expect(page.locator('[data-testid="checkbox-multi-az"]')).toBeVisible();
    await expect(page.locator('[data-testid="btn-run-simulation"]')).toBeVisible();
  });

  test('Executes simulation, displays trade-off results, and persists to history across reload', async ({ page }) => {
    await page.goto('/simulator');
    await expect(page.locator('h1')).toContainText('Counterfactual Scenario Simulator');

    // Set scenario parameters
    const testScenarioName = `E2E Scale-Out Test ${Date.now()}`;
    await page.fill('[data-testid="input-scenario-name"]', testScenarioName);
    await page.selectOption('[data-testid="select-baseline-type"]', 't3.medium');
    await page.fill('[data-testid="input-baseline-count"]', '2');
    await page.selectOption('[data-testid="select-alt-type"]', 'c6i.xlarge');
    await page.fill('[data-testid="input-alt-count"]', '4');

    const multiAzCheck = page.locator('[data-testid="checkbox-multi-az"]');
    if (!(await multiAzCheck.isChecked())) {
      await multiAzCheck.check();
    }

    // Intercept simulation API call
    const [compareResponse] = await Promise.all([
      page.waitForResponse((res) => res.url().includes('/api/v1/simulations/compare') && res.status() === 200),
      page.click('[data-testid="btn-run-simulation"]'),
    ]);

    const compareData = await compareResponse.json();
    expect(compareData.cost_difference_monthly).toBeGreaterThan(0);
    expect(compareData.availability_improvement_score).toBeGreaterThan(0);

    // Verify Results Section Display
    const resultsSection = page.locator('[data-testid="simulation-results"]');
    await expect(resultsSection).toBeVisible({ timeout: 10000 });

    // Recommendation
    const recBanner = page.locator('[data-testid="simulation-recommendation"]');
    await expect(recBanner).toBeVisible();
    await expect(recBanner).toContainText(compareData.recommendation);

    // 3 Trade-Off Metrics
    await expect(page.locator('[data-testid="result-cost-delta"]')).toBeVisible();
    await expect(page.locator('[data-testid="result-resilience-score"]')).toContainText(
      `+${compareData.availability_improvement_score.toFixed(0)}%`
    );
    await expect(page.locator('[data-testid="result-alt-cost"]')).toBeVisible();

    // Verify Simulation History Table updates with new entry
    const historySection = page.locator('[data-testid="simulation-history"]');
    await expect(historySection).toBeVisible();
    const historyRow = historySection.locator(`text=${testScenarioName}`).first();
    await expect(historyRow).toBeVisible({ timeout: 10000 });

    // Verify Persistence after Page Reload (Simulate fresh browser session)
    await page.reload();
    await expect(page.locator('h1')).toContainText('Counterfactual Scenario Simulator');
    const persistedRow = page.locator('[data-testid="simulation-history"]').locator(`text=${testScenarioName}`).first();
    await expect(persistedRow).toBeVisible({ timeout: 10000 });
  });

  test('Displays error alert when simulation API call fails', async ({ page }) => {
    await page.goto('/simulator');
    await expect(page.locator('h1')).toContainText('Counterfactual Scenario Simulator');

    // Mock API failure for /api/v1/simulations/compare
    await page.route('**/api/v1/simulations/compare', async (route) => {
      await route.fulfill({
        status: 500,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'Calculated topology exceeded maximum simulation quota' }),
      });
    });

    // Run simulation
    await page.click('[data-testid="btn-run-simulation"]');

    // Verify error banner is visible
    const errorBanner = page.locator('[data-testid="simulation-error"]');
    await expect(errorBanner).toBeVisible({ timeout: 10000 });
    await expect(errorBanner).toContainText('Calculated topology exceeded maximum simulation quota');
  });
});

