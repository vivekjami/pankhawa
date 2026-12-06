import { expect, test } from '@playwright/test';

type Win = {
	__map?: { loaded(): boolean; getLayer(id: string): unknown; getCenter(): { lat: number } };
};

test.beforeEach(async ({ page }) => {
	await page.goto('/');
	await page.waitForFunction(
		() => (window as unknown as { __mapLoaded?: boolean }).__mapLoaded,
		null,
		{
			timeout: 60_000
		}
	);
});

test('loads the map with a time scrubber and no data-age banner on sample data', async ({
	page
}) => {
	await expect(page.getByRole('application', { name: /map/i })).toBeVisible();
	await expect(page.getByLabel('Forecast time')).toBeVisible();
	await expect(page.getByText(/data is .* old/i)).toHaveCount(0);
});

test('changes the wind level', async ({ page }) => {
	const btn = page.getByRole('button', { name: '1.5 km' });
	await btn.click();
	await expect(btn).toHaveAttribute('aria-pressed', 'true');
	await expect(page).toHaveURL(/lvl=p850/);
});

test('scrubbing moves the time and the URL', async ({ page }) => {
	const slider = page.getByLabel('Forecast time');
	const before = await slider.inputValue();
	await slider.fill(String(Number(before) - 6 * 3_600_000));
	await expect(page).toHaveURL(/t=\d{8}T\d{2}Z/);
});

test('shows and hides sightings', async ({ page }) => {
	await page.waitForFunction(() => (window as unknown as Win).__map?.getLayer('sightings-circles'));
	const birds = page.getByRole('button', { name: 'Birds' });
	await birds.click();
	await expect(birds).toHaveAttribute('aria-pressed', 'false');
	await birds.click();
	await expect(birds).toHaveAttribute('aria-pressed', 'true');
});

test('My sky tonight works for a searched city', async ({ page }) => {
	await page.getByRole('button', { name: 'My sky tonight' }).click();
	await page.getByPlaceholder(/Pune/).fill('Pune');
	await page.locator('.matches button').first().click();
	await expect(page.getByText('Sunset')).toBeVisible();
	await expect(page.getByText(/km\/h from the/)).toBeVisible();
});

test('a copied URL restores the view', async ({ page }) => {
	await page.goto('/?lat=19.076&lon=72.878&z=5.5');
	await page.waitForFunction(() => (window as unknown as { __mapLoaded?: boolean }).__mapLoaded);
	const lat = await page.evaluate(() => (window as unknown as Win).__map!.getCenter().lat);
	expect(lat).toBeCloseTo(19.076, 2);
});

test('about and data pages load', async ({ page }) => {
	await page.goto('/data');
	await expect(page.getByText('ECMWF Open Data')).toBeVisible();
	await page.goto('/about');
	await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
});

test('opens offline after one visit (PWA)', async ({ page, context }) => {
	await page.evaluate(() => navigator.serviceWorker.ready.then(() => true));
	// the first visit installs the worker; the second one fills the caches through it
	await page.reload();
	await expect(page.getByLabel('Forecast time')).toBeVisible();
	// let the first manifest and wind frames land in the cache
	await page.waitForTimeout(3000);
	await context.setOffline(true);
	await page.reload();
	await expect(page.getByLabel('Forecast time')).toBeVisible({ timeout: 20_000 });
});
