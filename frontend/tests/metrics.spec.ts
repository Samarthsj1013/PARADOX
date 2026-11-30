import { test, expect } from '@playwright/test';

test('approved snapshot metric comes from the live API', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByText('Backend connected')).toBeVisible();
  const dataset = page.getByLabel('Dataset');
  const testSnapshot = '14368de0-2fcd-4916-b922-b6d5a57d1283';
  await expect(dataset.locator(`option[value="${testSnapshot}"]`)).toHaveCount(1, { timeout: 30000 });
  await dataset.selectOption(testSnapshot);
  await page.getByLabel('Metric').selectOption('gross_sales');
  await page.getByRole('button', { name: 'Calculate' }).click();
  await expect(page.getByText('Monthly results')).toBeVisible({ timeout: 30000 });
  await expect(page.getByText(/INR 1,268,848\.81/)).toBeVisible();
});
