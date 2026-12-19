import { test, expect } from '@playwright/test';

test.describe('Resilience Debt Ledger & Status Transition Workflow', () => {
  test.beforeEach(async ({ page }) => {
    // 1. Authenticate as Admin
    await page.goto('/login');
    await page.fill('input[type="email"]', 'admin@atlas.local');
    await page.fill('input[type="password"]', 'Admin12345!');
    await page.click('button[type="submit"]');
    await page.waitForURL('**/dashboard');

    // 2. Navigate to Resilience Debt Page
    await page.goto('/resilience');
    await expect(page.locator('h1')).toContainText('Resilience Debt Ledger');
  });

  test('displays governance disclosure banner stating no live AWS changes occur', async ({ page }) => {
    // Requirement 7: Clearly disclose ledger updates do NOT remediate actual AWS resources
    const disclosure = page.locator('text=Governance & Ledger Tracking Disclosure');
    await expect(disclosure).toBeVisible();
    await expect(page.locator('text=does NOT execute live infrastructure alterations or remediate actual AWS resources')).toBeVisible();
  });

  test('transitions debt item to IN_PROGRESS (Start Remediation)', async ({ page }) => {
    // Ensure item has start remediation button or reopen it first
    const firstItem = page.locator('[data-testid^="debt-item-"]').first();
    await expect(firstItem).toBeVisible();

    const itemId = (await firstItem.getAttribute('data-testid'))!.replace('debt-item-', '');
    const startRemediationBtn = page.locator(`[data-testid="btn-start-remediation-${itemId}"]`);
    const reopenBtn = page.locator(`[data-testid="btn-reopen-${itemId}"]`);

    if (await reopenBtn.isVisible()) {
      await reopenBtn.click();
      await expect(page.locator(`[data-testid="status-badge-${itemId}"]`)).toContainText(/open/i);
    }

    await expect(startRemediationBtn).toBeVisible();
    await startRemediationBtn.click();

    // Verify status transitions to IN_PROGRESS
    const badge = page.locator(`[data-testid="status-badge-${itemId}"]`);
    await expect(badge).toContainText(/in progress/i);

    // Verify success banner
    const successBanner = page.locator('[data-testid="debt-success-message"]');
    await expect(successBanner).toBeVisible();
    await expect(successBanner).toContainText(/IN PROGRESS/i);
  });

  test('transitions debt item to RESOLVED with confirmation modal and optional notes', async ({ page }) => {
    const firstItem = page.locator('[data-testid^="debt-item-"]').first();
    await expect(firstItem).toBeVisible();
    const itemId = (await firstItem.getAttribute('data-testid'))!.replace('debt-item-', '');

    // Click "Mark Resolved" to open confirmation modal
    const markResolvedBtn = page.locator(`[data-testid="btn-mark-resolved-${itemId}"]`);
    await expect(markResolvedBtn).toBeVisible();
    await markResolvedBtn.click();

    // Verify Confirmation Modal appears (Requirement 4)
    const modal = page.locator('[data-testid="debt-confirm-modal"]');
    await expect(modal).toBeVisible();
    await expect(modal).toContainText('Confirm Debt Resolution');
    await expect(modal).toContainText(/Target Status:\s*resolved/i);
    await expect(modal).toContainText('does not alter live infrastructure');

    // Fill optional resolution notes (Requirement 3)
    const notesInput = page.locator('[data-testid="input-resolution-notes"]');
    await notesInput.fill('Configured automated multi-AZ snapshot schedule in terraform module rds_backup');

    // Confirm status update
    const confirmBtn = page.locator('[data-testid="btn-confirm-status-update"]');
    await confirmBtn.click();

    // Verify modal closes
    await expect(modal).not.toBeVisible();

    // Verify status badge is RESOLVED
    const badge = page.locator(`[data-testid="status-badge-${itemId}"]`);
    await expect(badge).toContainText(/resolved/i);

    // Verify resolved timestamp is displayed with correct label (Requirement 3)
    const resolvedTimestamp = page.locator(`[data-testid="timestamp-resolved-${itemId}"]`);
    await expect(resolvedTimestamp).toBeVisible();
    await expect(resolvedTimestamp).toContainText(/Resolved/i);

    // Verify notes are displayed on the card
    await expect(firstItem).toContainText('Configured automated multi-AZ snapshot schedule in terraform module rds_backup');

    // Verify persistence across page refresh
    const refreshBtn = page.locator('#btn-refresh-debt');
    await refreshBtn.click();
    await expect(badge).toContainText(/resolved/i);
    await expect(resolvedTimestamp).toBeVisible();
  });

  test('transitions debt item to ACCEPTED risk with confirmation modal and rationale', async ({ page }) => {
    // Wait for debt items list to render
    const items = page.locator('[data-testid^="debt-item-"]');
    const targetItem = items.nth(1);
    await expect(targetItem).toBeVisible();
    expect(await items.count()).toBeGreaterThanOrEqual(2);
    const itemId = (await targetItem.getAttribute('data-testid'))!.replace('debt-item-', '');

    // Click "Accept Risk" to open confirmation modal
    const acceptRiskBtn = page.locator(`[data-testid="btn-accept-risk-${itemId}"]`);
    await expect(acceptRiskBtn).toBeVisible();
    await acceptRiskBtn.click();

    // Verify Confirmation Modal appears (Requirement 4)
    const modal = page.locator('[data-testid="debt-confirm-modal"]');
    await expect(modal).toBeVisible();
    await expect(modal).toContainText('Confirm Risk Acceptance');
    await expect(modal).toContainText(/Target Status:\s*accepted/i);

    // Fill risk rationale
    const notesInput = page.locator('[data-testid="input-resolution-notes"]');
    await notesInput.fill('Accepted by Lead Solutions Architect: Non-critical telemetry node, failover not required.');

    // Confirm
    const confirmBtn = page.locator('[data-testid="btn-confirm-status-update"]');
    await confirmBtn.click();

    // Verify modal closes
    await expect(modal).not.toBeVisible();

    // Verify status badge is ACCEPTED
    const badge = page.locator(`[data-testid="status-badge-${itemId}"]`);
    await expect(badge).toContainText(/accepted/i);

    // Verify accepted timestamp is displayed with "Accepted" label (Requirement 3), NOT "Resolved"
    const acceptedTimestamp = page.locator(`[data-testid="timestamp-accepted-${itemId}"]`);
    await expect(acceptedTimestamp).toBeVisible();
    await expect(acceptedTimestamp).toContainText(/Accepted/i);
    const resolvedTimestamp = page.locator(`[data-testid="timestamp-resolved-${itemId}"]`);
    await expect(resolvedTimestamp).not.toBeVisible();

    // Verify rationale displays
    await expect(targetItem).toContainText('Accepted by Lead Solutions Architect: Non-critical telemetry node');

    // Verify DB persistence after reloading the page
    await page.reload();
    await expect(badge).toContainText(/accepted/i);
    await expect(acceptedTimestamp).toBeVisible();
  });

  test('displays API error banner if status update fails', async ({ page }) => {
    const firstItem = page.locator('[data-testid^="debt-item-"]').first();
    await expect(firstItem).toBeVisible();
    const itemId = (await firstItem.getAttribute('data-testid'))!.replace('debt-item-', '');

    // Intercept PUT /api/v1/resilience/debt/*/status to return simulated server error
    await page.route('**/api/v1/resilience/debt/*/status', async (route) => {
      await route.fulfill({
        status: 500,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'Simulated Database Write Failure: Lock Conflict' }),
      });
    });

    // Try to trigger transition
    const markResolvedBtn = page.locator(`[data-testid="btn-mark-resolved-${itemId}"]`);
    if (await markResolvedBtn.isVisible()) {
      await markResolvedBtn.click();
      const confirmBtn = page.locator('[data-testid="btn-confirm-status-update"]');
      await confirmBtn.click();
    } else {
      const reopenBtn = page.locator(`[data-testid="btn-reopen-${itemId}"]`);
      await reopenBtn.click();
    }

    // Verify API Error Banner appears (Requirement 6)
    const errorBanner = page.locator('[data-testid="debt-api-error"]');
    await expect(errorBanner).toBeVisible();
    await expect(errorBanner).toContainText('Simulated Database Write Failure: Lock Conflict');
  });
});
