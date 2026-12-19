import { test, expect } from '@playwright/test';

test.describe('Module 08: Cloud Cost Intelligence Integration', () => {
  test.beforeEach(async ({ page }) => {
    // 1. Authenticate as Admin
    await page.goto('/login');
    await page.fill('input[type="email"]', 'admin@atlas.local');
    await page.fill('input[type="password"]', 'Admin12345!');
    await page.click('button[type="submit"]');
    await page.waitForURL('**/dashboard');
  });

  test('Navigates to /cost via sidebar, displays disclosures and summary metrics', async ({ page }) => {
    // 1. Navigate via sidebar link
    const sidebarLink = page.locator('nav a', { hasText: 'Cost Intelligence' });
    await expect(sidebarLink).toBeVisible();
    await sidebarLink.click();
    await page.waitForURL('**/cost');

    // 2. Verify Page Title & Module Badge
    await expect(page.locator('h1')).toContainText('Cloud Cost Intelligence');
    await expect(page.locator('text=Module 08')).toBeVisible();

    // 3. Verify Reference Catalog Disclosures Banner
    const disclosureBanner = page.locator('[data-testid="cost-disclosure-banner"]');
    await expect(disclosureBanner).toBeVisible();
    await expect(disclosureBanner).toContainText('Static Reference Pricing Basis');
    await expect(disclosureBanner).toContainText('Continuous Operational Model');
    await expect(disclosureBanner).toContainText('Not Live AWS Billing');
    await expect(disclosureBanner).toContainText('Coverage Boundaries');

    // 4. Verify Summary Cards
    const summaryCards = page.locator('[data-testid="cost-summary-cards"]');
    await expect(summaryCards).toBeVisible();
    await expect(page.locator('[data-testid="summary-total-monthly"]')).toBeVisible();
    await expect(page.locator('[data-testid="summary-net-delta"]')).toBeVisible();
    await expect(page.locator('[data-testid="summary-pricing-source"]')).toBeVisible();

    // 5. Verify Anomalies and Recommendations Sections
    await expect(page.locator('[data-testid="cost-anomalies-section"]')).toBeVisible();
    await expect(page.locator('[data-testid="cost-recommendations-section"]')).toBeVisible();
    await expect(page.locator('[data-testid="cost-breakdown-section"]')).toBeVisible();
  });

  test('Displays cost breakdown, anomalies or empty state, and persists across reload', async ({ page }) => {
    await page.goto('/cost');
    await expect(page.locator('h1')).toContainText('Cloud Cost Intelligence');

    // Intercept summary API response
    const [summaryResponse] = await Promise.all([
      page.waitForResponse((res) => res.url().includes('/api/v1/cost/summary') && res.status() === 200),
      page.click('[data-testid="btn-refresh-cost"]'),
    ]);

    const summaryData = await summaryResponse.json();
    expect(summaryData).toHaveProperty('total_estimated_monthly');
    expect(summaryData).toHaveProperty('monthly_net_delta');

    // Verify breakdown section content
    const breakdownSection = page.locator('[data-testid="cost-breakdown-section"]');
    await expect(breakdownSection).toBeVisible();

    if (summaryData.breakdown && summaryData.breakdown.length > 0) {
      const breakdownTable = page.locator('[data-testid="cost-breakdown-table"]');
      await expect(breakdownTable).toBeVisible();
      await expect(page.locator('[data-testid="cost-row-0"]')).toBeVisible();
    } else {
      await expect(page.locator('[data-testid="empty-breakdown-notice"]')).toBeVisible();
    }

    // Verify anomalies section content
    if (summaryData.anomalies && summaryData.anomalies.length > 0) {
      await expect(page.locator('[data-testid="anomalies-list"]')).toBeVisible();
    } else {
      await expect(page.locator('[data-testid="no-anomalies-banner"]')).toBeVisible();
    }

    // Reload page to verify persistence and stability across refresh
    await page.reload();
    await expect(page.locator('h1')).toContainText('Cloud Cost Intelligence');
    await expect(page.locator('[data-testid="cost-summary-cards"]')).toBeVisible();
    await expect(page.locator('[data-testid="cost-breakdown-section"]')).toBeVisible();
  });

  test('Displays error alert and retry button when cost summary API call fails', async ({ page }) => {
    // Mock API failure for /api/v1/cost/summary
    await page.route('**/api/v1/cost/summary', async (route) => {
      await route.fulfill({
        status: 500,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'Cloud catalog service temporarily unavailable' }),
      });
    });

    await page.goto('/cost');

    // Verify error state
    const errorState = page.locator('[data-testid="cost-error-state"]');
    await expect(errorState).toBeVisible({ timeout: 10000 });
    await expect(errorState).toContainText('Failed to Load Cost Summary');
    await expect(errorState).toContainText('Cloud catalog service temporarily unavailable');
    await expect(page.locator('[data-testid="btn-retry-cost"]')).toBeVisible();
  });

  test('Change Detail page displays Pre-Deployment Cost Impact and persists across refresh', async ({ page }) => {
    // 1. Navigate to Changes page
    await page.goto('/changes');
    await expect(page.locator('h1')).toContainText('Change Intelligence');

    // 2. Click on the change request
    const changeLink = page.locator('text=Q4 Database & Ingress Migration').first();
    await expect(changeLink).toBeVisible();
    await changeLink.click();
    await page.waitForURL('**/changes/*');

    // 3. Verify Pre-Deployment Cost Impact section is rendered
    const costImpact = page.locator('[data-testid="change-cost-impact"]');
    await expect(costImpact).toBeVisible({ timeout: 10000 });
    await expect(costImpact).toContainText('Pre-Deployment Cost Impact');
    await expect(costImpact).toContainText('Module 08');

    // 4. Verify Cost Metrics
    await expect(page.locator('[data-testid="cost-net-delta-badge"]')).toBeVisible();
    await expect(page.locator('[data-testid="cost-total-before"]')).toBeVisible();
    await expect(page.locator('[data-testid="cost-total-after"]')).toBeVisible();
    await expect(page.locator('[data-testid="cost-percent-change"]')).toBeVisible();

    // 5. Verify Line-Item Table
    const itemsTable = page.locator('[data-testid="change-cost-items-table"]');
    await expect(itemsTable).toBeVisible();

    // 6. Test page reload: verify cost impact remains visible after refresh
    await page.reload();
    await expect(page.locator('[data-testid="change-cost-impact"]')).toBeVisible({ timeout: 10000 });
    await expect(page.locator('[data-testid="cost-net-delta-badge"]')).toBeVisible();
  });
});

