import { test, expect } from '@playwright/test';

test.describe('Beginner Guided Demo (Steps 1–9) & Full Navigation Smoke', () => {
  test('walks through every step (1–9) of the Guided Demo inside /welcome and verifies all sidebar navigation links', async ({
    page,
  }) => {
    const pageErrors: string[] = [];
    page.on('pageerror', (err) => pageErrors.push(err.message));

    // 1. Login
    await page.goto('/login');
    await page.fill('input[type="email"]', 'admin@atlas.local');
    await page.fill('input[type="password"]', 'Admin12345!');
    await page.click('button[type="submit"]');
    await page.waitForURL('**/dashboard');

    // 2. Navigate to /welcome via Sidebar Link ("Guided Demo")
    await page.click('a[href="/welcome"]');
    await page.waitForURL('**/welcome');
    await expect(page.locator('[data-testid="welcome-screen"]')).toBeVisible();
    await page.click('[data-testid="btn-start-guided-demo"]');

    // Step 1 — Understand ATLAS
    await expect(page.getByRole('heading', { name: /Step 1 — Understand ATLAS/i })).toBeVisible();
    await page.click('[data-testid="btn-guided-next"]');

    // Step 2 — Try a Sample Terraform Plan (Scenario B)
    await expect(page.getByRole('heading', { name: /Step 2 — Try a Sample Terraform Plan/i })).toBeVisible();
    await expect(page.locator('[data-testid="btn-guided-next"]')).toBeDisabled();
    await page.click('[data-testid="select-scenario-b"]');
    await page.click('[data-testid="btn-run-sample-scenario"]');

    // Step 3 — Analyse Infrastructure Resources
    await expect(page.getByRole('heading', { name: /Step 3 — Analyse Infrastructure Resources/i })).toBeVisible({
      timeout: 15000,
    });
    await expect(page.locator('text=aws_rds_instance.primary_db')).toBeVisible();
    await page.click('[data-testid="btn-guided-next"]');

    // Step 4 — Explore Dependency Graph
    await expect(page.getByRole('heading', { name: /Step 4 — Explore Dependency Graph/i })).toBeVisible();
    await expect(page.locator('.react-flow')).toBeVisible();
    await page.click('[data-testid="btn-guided-next"]');

    // Step 5 — Understand Risk, Security & Cost
    await expect(page.getByRole('heading', { name: /Step 5 — Understand Risk, Security & Cost/i })).toBeVisible();
    await expect(page.locator('text=RISK SCORE:')).toBeVisible();
    await expect(page.locator('text=Estimated Monthly Cost Change')).toBeVisible();
    await expect(page.locator('text=NOT live billing')).toBeVisible();
    await page.click('[data-testid="btn-guided-next"]');

    // Step 6 — Compare Counterfactual Scenarios (Simulated)
    await expect(page.getByRole('heading', { name: /Step 6 — Compare Counterfactual Scenarios/i })).toBeVisible();
    await page.click('[data-testid="btn-guided-sim"]');
    await expect(page.locator('text=SIMULATED MODEL ESTIMATE')).toBeVisible({ timeout: 10000 });
    await page.click('[data-testid="btn-guided-next"]');

    // Step 7 — Run a Safe Resilience Test
    await expect(page.getByRole('heading', { name: /Step 7 — Run a Safe Resilience Test/i })).toBeVisible();
    await page.click('[data-testid="btn-guided-chaos"]');
    await expect(page.locator('text=SIMULATED').first()).toBeVisible({ timeout: 10000 });
    await expect(page.locator('text=MTTD:')).toBeVisible();
    await expect(page.locator('text=MTTR:')).toBeVisible();
    await page.click('[data-testid="btn-guided-next"]');

    // Step 8 — Generate Cloud Consequence Passport
    await expect(page.getByRole('heading', { name: /Step 8 — Generate Cloud Consequence Passport/i })).toBeVisible();
    await page.click('[data-testid="btn-guided-passport"]');
    await expect(page.locator('text=Passport Sealed: CCP-')).toBeVisible({ timeout: 10000 });
    await expect(page.locator('text=SHA-256:')).toBeVisible();
    await page.click('[data-testid="btn-guided-next"]');

    // Step 9 — Review Governance & Approval Rules
    await expect(page.getByRole('heading', { name: /Step 9 — Review Governance/i })).toBeVisible();
    await expect(page.locator('text=Deployment Eligibility Decision:')).toBeVisible();

    // Verify Previous Step / Stepper revisitation works cleanly
    await page.click('button:has-text("Previous Step")');
    await expect(page.getByRole('heading', { name: /Step 8 — Generate Cloud Consequence Passport/i })).toBeVisible();
    await page.click('[data-testid="guided-step-9"]');
    await expect(page.getByRole('heading', { name: /Step 9 — Review Governance/i })).toBeVisible();

    // 3. Verify every sidebar link loads cleanly with proper heading & What/Why/How ModuleGuide where applicable
    const navChecks = [
      { href: '/dashboard', heading: 'Platform Overview', hasGuide: false },
      { href: '/infrastructure', heading: 'Infrastructure Universe', hasGuide: true },
      { href: '/changes', heading: 'Change Intelligence', hasGuide: true },
      { href: '/simulator', heading: 'Counterfactual Scenario Simulator', hasGuide: true },
      { href: '/cost', heading: 'Cloud Cost Intelligence', hasGuide: true },
      { href: '/chaos', heading: 'Chaos Engineering Laboratory', hasGuide: true },
      { href: '/security', heading: 'Security Intelligence', hasGuide: true },
      { href: '/resilience', heading: 'Resilience Debt Ledger', hasGuide: true },
      { href: '/passports', heading: 'Cloud Consequence Passports', hasGuide: true },
      { href: '/governance', heading: 'Deployment Governance', hasGuide: true },
      { href: '/settings', heading: 'Settings', hasGuide: true },
    ];

    for (const item of navChecks) {
      await page.click(`a[href="${item.href}"]`);
      await page.waitForURL(`**${item.href}`);
      await expect(page.locator('h1')).toContainText(item.heading);
      if (item.hasGuide) {
        const guide = page.locator('[data-testid="module-guide"]');
        await expect(guide).toBeVisible();
        await expect(guide).toContainText('What it does');
        await expect(guide).toContainText('Why it matters');
        await expect(guide).toContainText('How to use it');
        await expect(page.locator('[data-testid="module-data-basis"]')).toBeVisible();
      }
    }

    expect(pageErrors).toEqual([]);
  });
});

