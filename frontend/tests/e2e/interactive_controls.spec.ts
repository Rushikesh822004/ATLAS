import { test, expect } from '@playwright/test';

test.describe('All Major UI Buttons, Tabs, Memory, Governance & Settings Verification', () => {
  test('tests Dashboard CTAs, Infrastructure Memory & Audit Trail tabs, Passport PDF download, Governance decision submission, and Settings save', async ({
    page,
  }) => {
    const pageErrors: string[] = [];
    page.on('pageerror', (err) => pageErrors.push(err.message));

    // 1. Authenticate as Admin
    await page.goto('/login');
    await page.fill('input[type="email"]', 'admin@atlas.local');
    await page.fill('input[type="password"]', 'Admin12345!');
    await page.click('button[type="submit"]');
    await page.waitForURL('**/dashboard');

    // 2. Dashboard Quick Action buttons ("Refresh", "Guided Demo", "Submit Plan")
    await page.click('button:has-text("Refresh")');
    await page.click('[data-testid="btn-dashboard-guided-tour"]');
    await page.waitForURL('**/welcome');
    await page.click('[data-testid="btn-open-workspace"]');
    await page.waitForURL('**/dashboard');
    await page.click('button:has-text("Submit Plan")');
    await page.waitForURL('**/changes');

    // 3. Submit Scenario A (Safe Change) -> inspect Change Detail quick-action links & generate Passport
    await page.click('button:has-text("New Analysis")');
    await expect(page.locator('text=Load Self-Contained Test Scenario')).toBeVisible({ timeout: 10000 });
    await page.click('button:has-text("Scenario A")');
    await page.click('button[type="submit"]:has-text("Submit for Analysis")');
    await page.waitForURL('**/changes/*', { timeout: 15000 });

    const genBtn = page.locator('[data-testid="btn-generate-passport"]');
    await expect(genBtn).toBeVisible({ timeout: 10000 });
    await genBtn.click();
    await expect(page.locator('[data-testid="passport-number"]')).toBeVisible({ timeout: 10000 });
    const scenarioChangeUrl = page.url();

    // 4. Open Passports Registry & verify Download PDF triggers real PDF download
    await page.goto('/passports');
    const pdfBtn = page.locator('[data-testid^="btn-export-passport-pdf-"]').first();
    await expect(pdfBtn).toBeVisible();
    const [download] = await Promise.all([
      page.waitForEvent('download'),
      pdfBtn.click(),
    ]);
    expect(download.suggestedFilename()).toContain('.pdf');

    // 5. Return to Scenario A Change Detail -> Click "Governance Gate" button -> Submit Signed Approval Decision
    await page.goto(scenarioChangeUrl);
    await page.click('button:has-text("Governance Gate")');
    await page.waitForURL('**/governance?changeId=*');
    await expect(page.locator('h1')).toContainText('Deployment Governance');
    const submitGov = page.locator('[data-testid="btn-submit-governance"]');
    await expect(submitGov).toBeVisible({ timeout: 10000 });
    await page.fill('[data-testid="input-governance-comments"]', 'E2E interactive button approval test');
    await submitGov.click();
    await expect(page.locator('[data-testid="governance-submit-success"]')).toBeVisible({ timeout: 10000 });

    // 6. Infrastructure Memory tabs ("Assessment Memory" + "Audit Trail") display real persisted events
    await page.goto('/infrastructure');
    await page.click('[data-testid="tab-memory-history"]');
    await expect(page.locator('text=Compare Previous Assessments')).toBeVisible({ timeout: 10000 });
    await page.click('[data-testid="tab-memory-audit"]');
    await expect(page.locator('text=governance_approved').or(page.locator('text=change_created')).first()).toBeVisible({
      timeout: 10000,
    });

    // 7. Settings page displays live backend health and saves region UI preference
    await page.goto('/settings');
    await expect(page.locator('h1')).toContainText('Platform Settings');
    await expect(page.locator('text=Live Backend Health')).toBeVisible();
    await expect(page.locator('text=HEALTHY').first()).toBeVisible({ timeout: 10000 });
    await page.click('button:has-text("Save UI Preference")');
    await expect(page.locator('text=Browser UI region preference saved to local storage.')).toBeVisible();

    expect(pageErrors).toEqual([]);
  });
});

