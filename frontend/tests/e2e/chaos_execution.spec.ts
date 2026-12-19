import { test, expect } from '@playwright/test';

test.describe('Chaos Engineering Laboratory Integration', () => {
  test('executes CPU Exhaustion Stress in lab, displays status transitions, and persists in history', async ({
    page,
  }) => {
    // 1. Login
    await page.goto('/login');
    await page.fill('input[type="email"]', 'admin@atlas.local');
    await page.fill('input[type="password"]', 'Admin12345!');
    await page.click('button[type="submit"]');

    await page.waitForURL('**/dashboard');

    // 2. Navigate to Chaos Laboratory
    await page.goto('/chaos');
    await expect(page.locator('h1')).toContainText('Chaos Engineering Laboratory');

    // 3. Locate CPU Exhaustion Stress "Run in Lab" button
    const runBtn = page.locator('[data-testid="btn-run-lab-cpu_stress"]');
    await expect(runBtn).toBeVisible();

    // 4. Click "Run in Lab" to trigger actual API workflow
    await runBtn.click();

    // 5. Verify Active Execution Status Banner appears
    const activeBanner = page.locator('[data-testid="active-execution-banner"]');
    await expect(activeBanner).toBeVisible();
    await expect(activeBanner).toContainText('CPU Exhaustion Stress');

    // Verify Completed status
    await expect(page.locator('[data-testid="execution-status-pill"]')).toContainText(/COMPLETED/i, {
      timeout: 15000,
    });
    await expect(activeBanner).toContainText('Simulated Mock Measurement');
    await expect(activeBanner).toContainText('MTTD:');
    await expect(activeBanner).toContainText('MTTR:');

    // 6. Verify Experiment Execution History Table updated
    const historyList = page.locator('[data-testid="experiment-history-list"]');
    await expect(historyList).toBeVisible();
    await expect(historyList).toContainText('CPU Exhaustion Stress');
    await expect(historyList).toContainText('cpu_stress');
    await expect(historyList).toContainText(/COMPLETED/i);
    await expect(historyList).toContainText('Simulated Mock Measurement');

    // 7. Verify Refresh preserves persisted record from DB
    const refreshBtn = page.locator('#btn-refresh-history');
    await refreshBtn.click();
    await expect(historyList).toContainText('CPU Exhaustion Stress');
  });

  test('displays error message if experiment creation or execution fails', async ({ page }) => {
    // 1. Login
    await page.goto('/login');
    await page.fill('input[type="email"]', 'admin@atlas.local');
    await page.fill('input[type="password"]', 'Admin12345!');
    await page.click('button[type="submit"]');

    await page.waitForURL('**/dashboard');

    // 2. Navigate to Chaos Laboratory
    await page.goto('/chaos');

    // 3. Intercept POST /api/v1/chaos/experiments to simulate a failure
    await page.route('**/api/v1/chaos/experiments', async (route) => {
      await route.fulfill({
        status: 400,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'Safety Guardrail: Simulated fault injection error' }),
      });
    });

    // 4. Trigger Container Termination
    const runBtn = page.locator('[data-testid="btn-run-lab-container_termination"]');
    await runBtn.click();

    // 5. Verify Error Banner displays error details
    const activeBanner = page.locator('[data-testid="active-execution-banner"]');
    await expect(activeBanner).toBeVisible();
    await expect(page.locator('[data-testid="execution-status-pill"]')).toContainText(/FAILED/i);
    await expect(activeBanner).toContainText('Safety Guardrail: Simulated fault injection error');
  });
});
