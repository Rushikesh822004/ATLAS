import { test, expect } from '@playwright/test';

test.describe('Infrastructure Universe Snapshot Drill-down & Topology', () => {
  test('clicks snapshot card, views 5 resources, topology graph with chokepoint, and navigates back', async ({
    page,
  }) => {
    // 1. Login
    await page.goto('/login');
    await page.fill('input[type="email"]', 'admin@atlas.local');
    await page.fill('input[type="password"]', 'Admin12345!');
    await page.click('button[type="submit"]');

    await page.waitForURL('**/dashboard');

    // 2. Navigate to Infrastructure Universe
    await page.goto('/infrastructure');
    await expect(page.locator('h1')).toContainText('Infrastructure Universe');

    // Verify snapshot card exists
    const snapshotCard = page.locator('[data-testid^="snapshot-card-"]').first();
    await expect(snapshotCard).toBeVisible();
    await expect(snapshotCard).toContainText('AWS US-East-1 Production Topology');
    await expect(snapshotCard).toContainText('5 resources');

    // 3. Click Snapshot Card to open drill-down view
    await snapshotCard.click();

    // Verify drill-down header and back button
    const backBtn = page.locator('#btn-back-to-snapshots');
    await expect(backBtn).toBeVisible();
    await expect(page.locator('h1')).toContainText('AWS US-East-1 Production Topology');

    // Verify Inferred Relationships Banner
    await expect(page.locator('text=Inferred Architectural Relationships')).toBeVisible();

    // Verify Potential Topological Chokepoint Banner with Caveat
    const chokepointBanner = page.locator('text=not a confirmed production SPOF');
    await expect(chokepointBanner).toBeVisible();

    // 4. Verify Topology Graph Section
    const topologyHeading = page.locator('h2:has-text("Resource Dependency Topology")');
    await expect(topologyHeading).toBeVisible();
    await expect(page.locator('text=5 nodes, 5 edges')).toBeVisible();

    // Verify node with potential chokepoint badge in graph
    await expect(page.locator('text=POTENTIAL CHOKEPOINT')).toBeVisible();

    // 5. Verify Resource Inventory Table (5 Resources)
    const inventoryHeading = page.locator('h2:has-text("Resource Inventory (5 resources)")');
    await expect(inventoryHeading).toBeVisible();

    const tableRows = page.locator('tbody tr');
    await expect(tableRows).toHaveCount(5);

    // Verify each expected resource is in the inventory table
    await expect(page.locator('td:has-text("api-gateway-node-1")')).toBeVisible();
    await expect(page.locator('td:has-text("prod-customer-db")')).toBeVisible();
    await expect(page.locator('td:has-text("frontend-sg")')).toBeVisible();
    await expect(page.locator('td:has-text("production-public-subnet-a")')).toBeVisible();
    await expect(page.locator('td:has-text("production-vpc")')).toBeVisible();

    // Verify IDs
    await expect(page.locator('td:has-text("i-01122334455667788")')).toBeVisible();
    await expect(page.locator('td:has-text("rds-prod-postgres-main")')).toBeVisible();
    await expect(page.locator('td:has-text("sg-0987654321fedcba0")')).toBeVisible();
    await expect(page.locator('td:has-text("subnet-0123456789abcdef0")')).toBeVisible();
    await expect(page.locator('td:has-text("vpc-0a1b2c3d4e5f6g7h8")')).toBeVisible();

    // 6. Test Back to Snapshots Navigation
    await backBtn.click();

    // Verify return to grid
    await expect(page.locator('h1')).toContainText('Infrastructure Universe');
    await expect(snapshotCard).toBeVisible();
    await expect(backBtn).not.toBeVisible();
  });
});

