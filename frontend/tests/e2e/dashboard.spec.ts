import { test, expect } from '@playwright/test';

const backendUrl = process.env.VITE_BACKEND_URL || 'http://127.0.0.1:8085';

test.describe('ATLAS Canonical Server & Dual-UI Suite', () => {
  test('standalone console loads successfully on backend port', async ({ page }) => {
    await page.goto(`${backendUrl}/console`);

    // Verify Title & Header
    await expect(page).toHaveTitle(/ATLAS/);
    await expect(page.locator('h1')).toContainText('ATLAS');

    // Verify Tab Navigation exists
    await expect(page.locator('#nav-dashboard')).toBeVisible();
    await expect(page.locator('#nav-changes')).toBeVisible();
    await expect(page.locator('#nav-simulator')).toBeVisible();
    await expect(page.locator('#nav-chaos')).toBeVisible();
    await expect(page.locator('#nav-passports')).toBeVisible();
    await expect(page.locator('#nav-governance')).toBeVisible();

    // Verify tab switching to Chaos Lab
    await page.click('#nav-chaos');
    await expect(page.locator('#tab-chaos')).toBeVisible();
    await expect(page.locator('#tab-chaos h2')).toContainText('Chaos Engineering Laboratory');

    // Verify tab switching to Passports
    await page.click('#nav-passports');
    await expect(page.locator('#tab-passports')).toBeVisible();
    await expect(page.locator('#tab-passports h2')).toContainText('Cloud Consequence Passports');

    // Return to dashboard
    await page.click('#nav-dashboard');
    await expect(page.locator('#tab-dashboard')).toBeVisible();
  });

  test('canonical backend API returns health status', async ({ request }) => {
    const response = await request.get(`${backendUrl}/api/v1/health`);
    expect(response.ok()).toBeTruthy();
    const data = await response.json();
    expect(data.status).toBe('healthy');
  });

  test('canonical backend API serves CSP headers', async ({ request }) => {
    const response = await request.get(`${backendUrl}/console`);
    const headers = response.headers();
    expect(headers['content-security-policy']).toBeDefined();
    expect(headers['content-security-policy']).toContain("default-src 'self'");
    expect(headers['content-security-policy']).toContain("script-src 'self'");
  });

  test('React frontend application loads successfully on port 3000', async ({ page }) => {
    await page.goto('/');

    // When not logged in, React router redirects to /login
    await expect(page).toHaveURL(/.*login/);
    await expect(page.locator('h1')).toContainText('ATLAS');
    await expect(page.locator('h2')).toContainText('Sign in to ATLAS');
    await expect(page.getByRole('button', { name: /Sign In/i })).toBeVisible();
  });
});

