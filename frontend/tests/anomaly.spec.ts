import { test, expect } from '@playwright/test';

test('anomaly preview uses a live approved event-time assessment', async ({page}) => {
  await page.goto('/anomalies');
  await expect(page.getByText('Backend connected')).toBeVisible();
  const dataset = page.getByLabel('Dataset');
  const id = '042a2254-a931-4beb-94ed-c0522269af56';
  await expect(dataset.locator(`option[value="${id}"]`)).toHaveCount(1, {timeout:30000});
  await dataset.selectOption(id);
  await page.getByLabel('Start').fill('2024-01-20');
  await page.getByLabel('End (exclusive)').fill('2024-01-30');
  await page.getByRole('button', {name:'Detect'}).click();
  await expect(page.getByText(/Result: no_anomaly/)).toBeVisible({timeout:30000});
  await expect(page.getByRole('img', {name:/Observed metric values/})).toBeVisible();
  await expect(page.getByText(/quality PASS/)).toBeVisible();
});
