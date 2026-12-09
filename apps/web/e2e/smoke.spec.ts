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
	const birds = page.getByRole('button', { name: /^Birds/ });
	await birds.click();
	await expect(birds).toHaveAttribute('aria-pressed', 'false');
	await birds.click();
	await expect(birds).toHaveAttribute('aria-pressed', 'true');
});

test('searching a city opens its place card with wind, sunset and birds', async ({ page }) => {
	await page.getByLabel('Search a place').fill('Pune');
	await page.locator('.matches button').first().click();
	await expect(page.getByText('Sunset')).toBeVisible();
	await expect(page.getByText(/km\/h from the/).first()).toBeVisible({ timeout: 15_000 });
	await page.getByRole('button', { name: 'Close details' }).click();
	await expect(page.getByText('Sunset')).toHaveCount(0);
});

test('shows the outlook (flying conditions) and the wind colour field', async ({ page }) => {
	await page.waitForFunction(() => {
		const m = (window as unknown as Win).__map;
		return !!m?.getLayer('outlook') && !!m?.getLayer('wind-heat');
	});
	const outlook = page.getByRole('button', { name: /Flying conditions|Outlook/ });
	await expect(outlook).toHaveAttribute('aria-pressed', 'true');
});

test('tapping the map opens a place card', async ({ page }) => {
	await page.mouse.click(640, 400);
	await expect(page.getByRole('article')).toBeVisible();
	await expect(page.getByText('Birds nearby')).toBeVisible();
});

test('tagged-bird journeys open a track card', async ({ page }) => {
	await page.getByRole('button', { name: 'Bar-headed Goose' }).click();
	await expect(page.getByText('km flown')).toBeVisible();
	await expect(page.getByText('Synthetic sample track, not real data')).toBeVisible();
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
