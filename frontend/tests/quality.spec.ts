import { test, expect } from '@playwright/test';

test('quality page uses the live approved snapshot assessment', async ({page}) => {
  await page.goto('/quality');
  await expect(page.getByText('Backend connected')).toBeVisible();
  const dataset = page.getByLabel('Dataset');
  const id = '14368de0-2fcd-4916-b922-b6d5a57d1283';
  await expect(dataset.locator(`option[value="${id}"]`)).toHaveCount(1, {timeout:30000});
  await dataset.selectOption(id);
  await page.getByRole('button',{name:'Assess'}).click();
  await expect(page.getByText(/Metric gate: PASS/)).toBeVisible({timeout:30000});
  await expect(page.getByText(/\d+ checks · 0 confirmed critical findings/)).toBeVisible();
  await expect(page.getByText('No findings in the evaluated checks.')).toBeVisible();
});
