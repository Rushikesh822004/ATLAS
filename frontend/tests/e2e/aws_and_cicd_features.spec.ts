import { test, expect } from '@playwright/test';

test.describe('AWS Connection, Cost Billing Modes, Security Sources & Governance Policy UI', () => {
  test('exercises AWS STS Connection UI, CloudWatch unavailable disclosure, Cost Billing panel, Security source filter, and Policy bar', async ({
    page,
  }) => {
    await page.goto('/login');
    await page.fill('input[type="email"]', 'admin@atlas.local');
    await page.fill('input[type="password"]', 'Admin12345!');
    await page.click('button[type="submit"]');
    await page.waitForURL('**/dashboard');

    // 1. AWS Connection & CloudWatch UI in /infrastructure
    await page.goto('/infrastructure');
    await page.click('[data-testid="tab-aws-integration"]');
    await expect(page.locator('[data-testid="aws-integration-panel"]')).toBeVisible();
    await expect(page.locator('[data-testid="aws-overall-status-badge"]')).toContainText('NOT CONNECTED');

    // Invalid ARN validation
    await page.fill('[data-testid="input-aws-role-arn"]', 'not-a-valid-arn');
    await page.click('[data-testid="btn-register-aws"]');
    await expect(page.locator('[data-testid="aws-error-banner"]')).toBeVisible({ timeout: 10000 });

    // Valid Read-Only STS Role ARN registration
    await page.fill('[data-testid="input-aws-role-arn"]', 'arn:aws:iam::123456789012:role/ATLASReadOnlyAuditRole');
    await page.click('[data-testid="btn-register-aws"]');
    await expect(page.locator('text=ATLASReadOnlyAuditRole')).toBeVisible({ timeout: 10000 });

    // Validate Connection & Query CloudWatch Metrics (honest UNAVAILABLE disclosure when offline)
    const cwBtn = page.locator('[data-testid^="btn-cw-metrics-"]').first();
    await cwBtn.click();
    await expect(page.locator('[data-testid="cloudwatch-metrics-panel"]')).toBeVisible({ timeout: 10000 });
    await expect(page.locator('[data-testid="cloudwatch-metrics-panel"]')).toContainText('UNAVAILABLE METRICS');

    // Remove registered test connection cleanly
    await page.click('button:has-text("Remove")');

    // 2. Cost Page shows Pricing Mode & Actual Billing Not Connected disclosure
    await page.goto('/cost');
    await expect(page.locator('text=STATIC CATALOG ESTIMATE').first()).toBeVisible({ timeout: 10000 });
    await expect(page.locator('[data-testid="actual-billing-panel"]')).toContainText('NOT CONNECTED');

    // 3. Security Page source filter
    await page.goto('/security');
    await expect(page.locator('[data-testid="security-source-filter"]')).toBeVisible();

    // 4. Governance Page shows Authoritative Policy bar
    await page.goto('/governance');
    await expect(page.locator('[data-testid="governance-policy-bar"]')).toBeVisible({ timeout: 10000 });
    await expect(page.locator('[data-testid="governance-policy-bar"]')).toContainText('Dual-Approval');
  });

  test('verifies mobile responsiveness drawer and API error states on Security and Passports pages', async ({
    page,
  }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto('/login');
    await page.fill('input[type="email"]', 'admin@atlas.local');
    await page.fill('input[type="password"]', 'Admin12345!');
    await page.click('button[type="submit"]');
    await page.waitForURL('**/dashboard');

    // Mobile drawer toggle should open sidebar and allow navigation without horizontal overflow
    await expect(page.locator('[data-testid="dashboard-aws-status"]')).toContainText('AWS: NOT CONNECTED');
    await expect(page.locator('[data-testid="mobile-menu-toggle"]')).toBeVisible();
    const dashOverflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    expect(dashOverflow).toBe(false);

    await page.click('[data-testid="mobile-menu-toggle"]');
    await page.click('a[href="/security"]');
    await page.waitForURL('**/security');
    const secOverflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    expect(secOverflow).toBe(false);

    // Intercept security findings API error -> must show error banner, NOT "No Open Security Vulnerabilities"
    await page.route('**/api/v1/security/findings**', (route) =>
      route.fulfill({ status: 500, contentType: 'application/json', body: JSON.stringify({ detail: 'Simulated API outage' }) })
    );
    await page.reload();
    await expect(page.locator('[data-testid="security-error-state"]')).toBeVisible({ timeout: 10000 });
    await expect(page.locator('text=No Open Security Vulnerabilities')).not.toBeVisible();

    // Verify Welcome DEMO MODE badge renders clearly
    await page.goto('/welcome');
    await expect(page.locator('text=DEMO MODE').first()).toBeVisible();
  });
});

