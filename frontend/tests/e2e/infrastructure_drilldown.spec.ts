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

    // Verify snapshot card exists with SEEDED DEMO identification badge
    const snapshotCard = page.locator('[data-testid^="snapshot-card-"]').first();
    await expect(snapshotCard).toBeVisible();
    await expect(snapshotCard).toContainText('AWS US-East-1 Production Topology');
    await expect(snapshotCard).toContainText('SEEDED DEMO');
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
    await expect(page.locator('[data-testid="graph-legend"]')).toContainText('Explicit (2)');
    await expect(page.locator('[data-testid="graph-legend"]')).toContainText('Inferred (3)');
    await expect(page.locator('[data-testid="graph-legend"]')).toContainText('Components: 1');

    // Verify node with potential chokepoint badge in graph
    await expect(page.locator('text=POTENTIAL CHOKEPOINT')).toBeVisible();

    // Verify clicking a node opens inspector with accurate upstream & downstream relationships
    await page.click('[data-testid="graph-node-aws_subnet.production-public-subnet-a"]');
    const inspector = page.locator('[data-testid="graph-node-inspector"]');
    await expect(inspector).toBeVisible();
    await expect(inspector).toContainText('Depends On (Upstream: 1)');
    await expect(inspector).toContainText('aws_vpc.production-vpc');

    // Verify graph section label and controls: filter by resource type, fit, fullscreen toggle, and reset layout
    await expect(page.locator('[data-testid="section-network-infra"]')).toContainText('Network Infrastructure');
    await expect(page.locator('[data-testid="btn-fit-view"]')).toBeVisible();
    await expect(page.locator('[data-testid="btn-zoom-in"]')).toBeVisible();
    await expect(page.locator('[data-testid="btn-zoom-out"]')).toBeVisible();
    await page.click('[data-testid="btn-fullscreen-graph"]');
    await expect(page.locator('[data-testid="btn-fullscreen-graph"]')).toContainText('Exit');
    await page.click('[data-testid="btn-fullscreen-graph"]');

    await page.selectOption('[data-testid="graph-type-filter"]', 'aws_vpc');
    await expect(page.locator('[data-testid="graph-legend"]')).toBeVisible();
    await page.click('[data-testid="btn-reset-layout"]');
    await expect(page.locator('[data-testid="graph-node-aws_subnet.production-public-subnet-a"]')).toBeVisible();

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

