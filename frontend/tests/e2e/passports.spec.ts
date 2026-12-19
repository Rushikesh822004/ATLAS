import { test, expect } from '@playwright/test';

test.describe('Module 11: Cloud Consequence Passport Integration', () => {
  test('Passport Registry loads, calls verify API, and displays HMAC-SHA256 valid result', async ({
    page,
  }) => {
    // 1. Login as Admin
    await page.goto('/login');
    await page.fill('input[type="email"]', 'admin@atlas.local');
    await page.fill('input[type="password"]', 'Admin12345!');
    await page.click('button[type="submit"]');

    await page.waitForURL('**/dashboard');

    // 2. Navigate to Passports page (Passport Registry loads)
    await page.goto('/passports');
    await expect(page.locator('h1')).toContainText('Cloud Consequence Passports');

    // 3. Verify CCP-2026-0001 is displayed
    const passportCard = page.locator('text=CCP-2026-0001').first();
    await expect(passportCard).toBeVisible();

    // 4. Click "Verify Signature" and intercept verify API call
    const [verifyResponse] = await Promise.all([
      page.waitForResponse((res) => res.url().includes('/api/v1/passports/') && res.url().endsWith('/verify')),
      page.locator('[data-testid^="btn-verify-"]').first().click(),
    ]);

    expect(verifyResponse.status()).toBe(200);
    const verifyData = await verifyResponse.json();
    expect(verifyData.is_valid).toBe(true);

    // 5. Verify cryptographic result banner is displayed
    const resultBanner = page.locator('[data-testid^="verification-result-"]').first();
    await expect(resultBanner).toBeVisible({ timeout: 10000 });
    await expect(resultBanner).toContainText('Cryptographically Verified (HMAC-SHA256 Valid)');
    await expect(resultBanner).toContainText('content hash:');
  });

  test('displays cryptographic failure state when signature or content is tampered', async ({
    page,
  }) => {
    // 1. Login as Admin
    await page.goto('/login');
    await page.fill('input[type="email"]', 'admin@atlas.local');
    await page.fill('input[type="password"]', 'Admin12345!');
    await page.click('button[type="submit"]');

    await page.waitForURL('**/dashboard');

    // 2. Mock tampered verification API response
    await page.route('**/api/v1/passports/*/verify', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          passport_number: 'CCP-2026-0001',
          status: 'issued',
          is_valid: false,
          content_hash: 'tampered-hash-00000000000000000000000000000000',
          issued_at: new Date().toISOString(),
        }),
      });
    });

    // 3. Navigate to Passports page
    await page.goto('/passports');
    await expect(page.locator('h1')).toContainText('Cloud Consequence Passports');

    // 4. Click "Verify Signature"
    const verifyBtn = page.locator('[data-testid^="btn-verify-"]').first();
    await expect(verifyBtn).toBeVisible();
    await verifyBtn.click();

    // 5. Verify failure state is displayed
    const failureBanner = page.locator('[data-testid^="verification-result-"]').first();
    await expect(failureBanner).toBeVisible({ timeout: 10000 });
    await expect(failureBanner).toContainText('Cryptographic Verification Failed (Integrity Breach Detected)');
  });

  test('Change Detail displays an existing passport', async ({ page }) => {
    // 1. Login as Admin
    await page.goto('/login');
    await page.fill('input[type="email"]', 'admin@atlas.local');
    await page.fill('input[type="password"]', 'Admin12345!');
    await page.click('button[type="submit"]');

    await page.waitForURL('**/dashboard');

    // 2. Navigate to Changes page
    await page.goto('/changes');
    await expect(page.locator('h1')).toContainText('Change Intelligence');

    // 3. Click on the change with existing passport (Q4 Database & Ingress Migration)
    const changeLink = page.locator('text=Q4 Database & Ingress Migration').first();
    await expect(changeLink).toBeVisible();
    await changeLink.click();

    await page.waitForURL('**/changes/*');

    // 4. Verify Consequence Passport section is present and displays passport details
    const passportSection = page.locator('[data-testid="passport-section"]');
    await expect(passportSection).toBeVisible();
    await expect(passportSection).toContainText('Consequence Passport');
    await expect(passportSection).toContainText('ISSUED');

    const passportNum = page.locator('[data-testid="passport-number"]');
    await expect(passportNum).toBeVisible();
    await expect(passportNum).toContainText('CCP-2026-0001');

    const viewBtn = page.locator('[data-testid="btn-view-passport"]');
    await expect(viewBtn).toBeVisible();
  });

  test('Generate Passport works when no passport exists and persists across page refresh', async ({
    page,
  }) => {
    // 1. Login as Admin
    await page.goto('/login');
    await page.fill('input[type="email"]', 'admin@atlas.local');
    await page.fill('input[type="password"]', 'Admin12345!');
    await page.click('button[type="submit"]');

    await page.waitForURL('**/dashboard');

    // 2. Navigate to Changes page
    await page.goto('/changes');
    await expect(page.locator('h1')).toContainText('Change Intelligence');

    // 3. Click on the change without passport (EKS Ingress & Gateway Controller Upgrade)
    const changeLink = page.locator('text=EKS Ingress & Gateway Controller Upgrade').first();
    await expect(changeLink).toBeVisible();
    await changeLink.click();

    await page.waitForURL('**/changes/*');

    // 4. Verify Generate button is visible
    const genBtn = page.locator('[data-testid="btn-generate-passport"]');
    await expect(genBtn).toBeVisible();

    // 5. Click Generate Passport and await generation API
    const [genResponse] = await Promise.all([
      page.waitForResponse((res) => res.url().includes('/api/v1/passports/generate/')),
      genBtn.click(),
    ]);

    expect(genResponse.status()).toBe(200);
    const genData = await genResponse.json();
    expect(genData.passport_number).toContain('CCP-');

    // 6. Verify success banner appears
    const successBanner = page.locator('[data-testid="passport-generate-success"]');
    await expect(successBanner).toBeVisible({ timeout: 10000 });
    await expect(successBanner).toContainText(genData.passport_number);

    // 7. Verify passport details are displayed
    const passportNum = page.locator('[data-testid="passport-number"]');
    await expect(passportNum).toBeVisible();
    await expect(passportNum).toContainText(genData.passport_number);

    // 8. Refresh the page and confirm persistence
    await page.reload();
    await expect(page.locator('[data-testid="passport-section"]')).toBeVisible();
    await expect(page.locator('[data-testid="passport-number"]')).toContainText(genData.passport_number);
    await expect(page.locator('[data-testid="btn-view-passport"]')).toBeVisible();
  });
});
