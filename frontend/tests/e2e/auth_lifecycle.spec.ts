import { test, expect } from '@playwright/test';

test.describe('Phase 5C: Frontend Authentication & Token Lifecycle', () => {
  test('Login stores tokens once, Sign Out revokes backend session and clears all storage', async ({ page, request }) => {
    await page.goto('/login');
    await page.fill('input[type="email"]', 'admin@atlas.local');
    await page.fill('input[type="password"]', 'Admin12345!');
    await page.click('button[type="submit"]');
    await page.waitForURL('**/dashboard');

    const tokens = await page.evaluate(() => ({
      access: localStorage.getItem('atlas_access_token'),
      refresh: localStorage.getItem('atlas_refresh_token'),
      zustandRaw: localStorage.getItem('atlas-auth'),
    }));
    expect(tokens.access).toBeTruthy();
    expect(tokens.refresh).toBeTruthy();
    // Raw tokens must not be duplicated inside Zustand atlas-auth persistence
    expect(tokens.zustandRaw).not.toContain(tokens.access!);
    expect(tokens.zustandRaw).not.toContain(tokens.refresh!);

    const [logoutRes] = await Promise.all([
      page.waitForResponse((res) => res.url().includes('/api/v1/auth/logout') && res.request().method() === 'POST'),
      page.click('[data-testid="btn-logout"]'),
    ]);
    expect(logoutRes.status()).toBe(200);
    await page.waitForURL('**/login');

    const afterLogout = await page.evaluate(() => ({
      access: localStorage.getItem('atlas_access_token'),
      refresh: localStorage.getItem('atlas_refresh_token'),
      zustand: localStorage.getItem('atlas-auth'),
    }));
    expect(afterLogout.access).toBeNull();
    expect(afterLogout.refresh).toBeNull();
    expect(afterLogout.zustand).toBeNull();

    // Old tokens are rejected by backend after UI sign out
    const meRes = await request.get('http://127.0.0.1:8085/api/v1/auth/me', {
      headers: { Authorization: `Bearer ${tokens.access}` },
    });
    expect(meRes.status()).toBe(401);

    const refRes = await request.post('http://127.0.0.1:8085/api/v1/auth/refresh', {
      data: { refresh_token: tokens.refresh },
    });
    expect(refRes.status()).toBe(401);
  });

  test('Expired/invalid access token triggers automatic refresh rotation without logging user out', async ({ page }) => {
    await page.goto('/login');
    await page.fill('input[type="email"]', 'admin@atlas.local');
    await page.fill('input[type="password"]', 'Admin12345!');
    await page.click('button[type="submit"]');
    await page.waitForURL('**/dashboard');

    const oldRefresh = await page.evaluate(() => localStorage.getItem('atlas_refresh_token'));
    expect(oldRefresh).toBeTruthy();

    // Corrupt access token only so next API request gets 401 and triggers /auth/refresh
    await page.evaluate(() => {
      localStorage.setItem('atlas_access_token', 'expired.invalid.token');
    });

    const [refreshRes] = await Promise.all([
      page.waitForResponse((res) => res.url().includes('/api/v1/auth/refresh') && res.status() === 200),
      page.goto('/changes'),
    ]);
    expect(refreshRes.status()).toBe(200);
    await expect(page.locator('h1')).toContainText('Change Intelligence');

    const newTokens = await page.evaluate(() => ({
      access: localStorage.getItem('atlas_access_token'),
      refresh: localStorage.getItem('atlas_refresh_token'),
    }));
    expect(newTokens.access).toBeTruthy();
    expect(newTokens.access).not.toBe('expired.invalid.token');
    expect(newTokens.refresh).toBeTruthy();
    expect(newTokens.refresh).not.toBe(oldRefresh);
  });
});
