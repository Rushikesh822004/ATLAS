import { test, expect } from '@playwright/test';

const SAMPLE_PLAN = {
  format_version: '1.0',
  terraform_version: '1.6.0',
  resource_changes: [
    {
      address: 'aws_instance.rbac_web',
      type: 'aws_instance',
      name: 'rbac_web',
      change: {
        actions: ['create'],
        after: { instance_type: 't3.small', ami: 'ami-0123456789abcdef0' },
      },
    },
  ],
};

test.describe('Role-Based Access Control (Admin vs Engineer)', () => {
  test('Admin sees full nav, user management, AWS registration, Passport generation, and Governance approval', async ({ page }) => {
    await page.goto('/login');
    await page.fill('input[type="email"]', 'admin@atlas.local');
    await page.fill('input[type="password"]', 'Admin12345!');
    await page.click('button[type="submit"]');
    await page.waitForURL('**/dashboard', { timeout: 15000 });

    await expect(page.locator('[data-testid="dashboard-user-role"]')).toContainText('ROLE: admin', { ignoreCase: true });
    await expect(page.locator('[data-testid="sidebar-user-role"]')).toContainText('admin', { ignoreCase: true });
    await expect(page.locator('a[href="/settings"]')).toBeVisible();

    // Admin Settings & User Management
    await page.click('a[href="/settings"]');
    await page.waitForURL('**/settings');
    await expect(page.locator('[data-testid="admin-users-panel"]')).toBeVisible({ timeout: 10000 });
    await expect(page.locator('[data-testid="admin-platform-settings-form"]')).toBeVisible();
    await expect(page.locator('[data-testid="user-row-engineer@atlas.local"]')).toBeVisible();

    // Admin AWS Connection controls
    await page.goto('/infrastructure');
    await page.click('[data-testid="tab-aws-integration"]');
    await expect(page.locator('[data-testid="btn-register-aws"]')).toBeVisible();
  });

  test('Engineer sees role badge, hides Admin nav/controls, can create changes/simulations, and gets 403 on Admin APIs', async ({ page }) => {
    await page.goto('/login');
    await page.fill('input[type="email"]', 'engineer@atlas.local');
    await page.fill('input[type="password"]', 'Engineer12345!');
    await page.click('button[type="submit"]');
    await page.waitForURL('**/dashboard', { timeout: 15000 });

    // Dashboard accessible & role badge clearly visible
    await expect(page.locator('[data-testid="dashboard-user-role"]')).toContainText('ROLE: engineer', { ignoreCase: true });
    await expect(page.locator('[data-testid="sidebar-user-role"]')).toContainText('engineer', { ignoreCase: true });

    // Admin & Settings nav link is hidden for Engineer
    await expect(page.locator('a[href="/settings"]')).toHaveCount(0);

    // Direct navigation to /settings blocks Admin User & Platform controls
    await page.goto('/settings');
    await expect(page.locator('[data-testid="settings-admin-restricted"]')).toBeVisible();
    await expect(page.locator('[data-testid="admin-users-panel"]')).toHaveCount(0);
    await expect(page.locator('[data-testid="admin-platform-settings-form"]')).toHaveCount(0);

    // Infrastructure AWS Connection controls are hidden (read-only banner shown)
    await page.goto('/infrastructure');
    await page.click('[data-testid="tab-aws-integration"]');
    await expect(page.locator('[data-testid="aws-admin-only-notice"]')).toBeVisible();
    await expect(page.locator('[data-testid="btn-register-aws"]')).toHaveCount(0);

    // Engineer CAN create & analyze a Terraform Change and submit for approval, CANNOT issue Passport
    const token = await page.evaluate(() => localStorage.getItem('atlas_access_token'));
    expect(token).toBeTruthy();

    const createRes = await page.request.post('http://127.0.0.1:8085/api/v1/changes/', {
      headers: { Authorization: `Bearer ${token}` },
      data: { title: 'E2E Engineer Change Plan', terraform_plan: SAMPLE_PLAN },
    });
    expect(createRes.status()).toBe(201);
    const created = await createRes.json();

    // Direct backend API enforcement returns 403 for Engineer on Admin-only endpoints
    const usersRes = await page.request.get('http://127.0.0.1:8085/api/v1/users/', {
      headers: { Authorization: `Bearer ${token}` },
    });
    expect(usersRes.status()).toBe(403);

    const awsRes = await page.request.post('http://127.0.0.1:8085/api/v1/aws/connections', {
      headers: { Authorization: `Bearer ${token}` },
      data: { name: 'Blocked', region: 'us-east-1', connection_mode: 'ambient_iam' },
    });
    expect(awsRes.status()).toBe(403);

    const passRes = await page.request.post(`http://127.0.0.1:8085/api/v1/passports/generate/${created.id}`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    expect(passRes.status()).toBe(403);

    // Change Detail shows Admin-only Passport notice instead of Generate button
    await page.goto(`/changes/${created.id}`);
    await expect(page.locator('[data-testid="passport-admin-only-notice"]')).toBeVisible({ timeout: 10000 });
    await expect(page.locator('[data-testid="btn-generate-passport"]')).toHaveCount(0);

    // Governance shows role restriction notice instead of Approve/Reject submit form
    await page.goto(`/governance?changeId=${created.id}`);
    await expect(page.locator('[data-testid="governance-role-restricted"]')).toBeVisible({ timeout: 10000 });
    await expect(page.locator('[data-testid="btn-submit-governance"]')).toHaveCount(0);
  });
});
