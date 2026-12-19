import { test, expect } from '@playwright/test';

test.describe('Module 09: Security Findings Resolve Workflow', () => {
  test('triggers security findings via Scenario C, resolves a finding via API, and persists across reload', async ({
    page,
  }) => {
    // 1. Authenticate cleanly
    await page.goto('/login');
    await page.fill('input[type="email"]', 'admin@atlas.local');
    await page.fill('input[type="password"]', 'Admin12345!');
    await page.click('button[type="submit"]');
    await page.waitForURL('**/dashboard');

    // 2. Upload built-in Scenario C (Public Security Group & Storage Exposure)
    await page.goto('/changes');
    await page.click('button:has-text("New Analysis")');
    await expect(page.locator('text=Load Self-Contained Test Scenario')).toBeVisible({ timeout: 10000 });
    await page.click('button:has-text("Scenario C")');
    await page.click('button[type="submit"]:has-text("Submit for Analysis")');
    await page.waitForURL('**/changes/*', { timeout: 15000 });

    // 3. Navigate to /security via sidebar
    await page.click('a[href="/security"]');
    await page.waitForURL('**/security');
    await expect(page.locator('h1')).toContainText('Security Intelligence');
    await expect(page.locator('[data-testid="module-guide"]')).toBeVisible();

    // 4. Verify open findings appear with plain-English explanations & Mark Resolved action
    const firstResolveBtn = page.locator('[data-testid^="btn-resolve-security-"]').first();
    await expect(firstResolveBtn).toBeVisible({ timeout: 10000 });
    const findingId = (await firstResolveBtn.getAttribute('data-testid'))!.replace('btn-resolve-security-', '');

    await expect(page.locator(`[data-testid="security-finding-${findingId}"]`)).toContainText('Why it matters:');
    await expect(page.locator(`[data-testid="security-finding-${findingId}"]`)).toContainText('Recommended Fix:');

    // 5. Click Mark Resolved and verify API update confirmation
    await firstResolveBtn.click();
    await expect(page.locator('text=Security finding marked as verified & resolved')).toBeVisible({ timeout: 10000 });

    // 6. Reload browser and enable "Show resolved" to confirm PostgreSQL/SQLite persistence
    await page.reload();
    await expect(page.locator('h1')).toContainText('Security Intelligence');
    await page.click('input[type="checkbox"]');
    const resolvedCard = page.locator(`[data-testid="security-finding-${findingId}"]`);
    await expect(resolvedCard).toBeVisible({ timeout: 10000 });
    await expect(resolvedCard).toContainText('VERIFIED RESOLVED');
  });
});

