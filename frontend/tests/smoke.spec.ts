import { test, expect } from '@playwright/test';
test('frontend connects to the running real backend', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByText('Backend connected')).toBeVisible();
  await expect(page.getByText('10 planned')).toBeVisible();
  await page.getByRole('link', { name: /Data Quality Centre/ }).click();
  await expect(page.getByRole('heading', { name: 'Data Quality Centre' })).toBeVisible();
});
