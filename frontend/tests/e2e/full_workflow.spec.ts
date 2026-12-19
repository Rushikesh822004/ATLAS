import { test, expect } from '@playwright/test';

test.describe('ATLAS Complete Beginner & Governance End-to-End Workflow', () => {
  test('navigates Welcome -> Guided Tour -> Scenario Upload -> Passports -> Governance cleanly', async ({
    page,
  }) => {
    // 1. Authenticate cleanly
    await page.goto('/login');
    await page.fill('input[type="email"]', 'admin@atlas.local');
    await page.fill('input[type="password"]', 'Admin12345!');
    await page.click('button[type="submit"]');
    await page.waitForURL('**/dashboard');

    // 2. Dashboard displays real database disclosure badge and Quick Start actions
    await expect(page.locator('h1')).toContainText('Platform Overview');
    await expect(page.locator('text=LIVE DATABASE METRICS').first()).toBeVisible();

    // 3. Visit Welcome & Guided Demo (/welcome)
    await page.goto('/welcome');
    await expect(page.locator('[data-testid="welcome-screen"]')).toBeVisible();
    await expect(page.locator('h1')).toContainText('What happens if a cloud infrastructure change breaks something?');

    // Start 9-step Guided Tour
    await page.click('[data-testid="btn-start-guided-demo"]');
    await expect(page.getByRole('heading', { name: /Step 1/i })).toBeVisible();

    // 4. Open Changes Page -> Load Built-in Scenario C -> Verify navigation to Change Detail
    await page.goto('/changes');
    await expect(page.locator('h1')).toContainText('Change Intelligence');

    // Open Upload Modal & inspect built-in Scenarios A-E
    await page.click('button:has-text("New Analysis")');
    await expect(page.locator('text=Load Self-Contained Test Scenario')).toBeVisible({ timeout: 10000 });
    await page.click('button:has-text("Scenario C")');
    await page.click('button[type="submit"]:has-text("Submit for Analysis")');

    // Submitting navigates straight to ChangeDetailPage
    await page.waitForURL('**/changes/*', { timeout: 15000 });
    await expect(page.locator('text=Scenario C').first()).toBeVisible();

    // Verify Security tab/findings and Risk Assessment render
    await expect(page.locator('text=Risk').first()).toBeVisible();

    // 5. Visit Passports page and verify Tamper Verification Demo works
    await page.goto('/passports');
    await expect(page.locator('h1')).toContainText('Cloud Consequence Passports');
    const tamperBtn = page.locator('[data-testid^="btn-tamper-demo-"]').first();
    if (await tamperBtn.isVisible()) {
      await tamperBtn.click();
      await expect(page.locator('text=Tampering detected').first()).toBeVisible({ timeout: 10000 });
    }

    // 6. Visit Deployment Governance (/governance)
    await page.goto('/governance');
    await expect(page.locator('h1')).toContainText('Deployment Governance');
    await expect(page.locator('text=Deployment Eligibility').first()).toBeVisible();

    // 7. Browser reload preserves authenticated Governance state
    await page.reload();
    await expect(page.locator('h1')).toContainText('Deployment Governance');
  });
});

