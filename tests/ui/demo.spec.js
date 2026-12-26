import { test, expect } from '@playwright/test';

// The dev server plays demos without narration: about 10 s for a whole one.
const launcher = async page => {
  await page.goto('/loup_garou/game/launcher.html');
  await page.locator('#tab-btn-config').click();
};

test.afterEach(async ({ page }) => {
  await launcher(page);
  const stop = page.locator('#btn-stop-demo');
  await expect(page.locator('#demo-preset option').first()).toBeAttached();
  if (await stop.isEnabled()) await stop.click();
});

test('a page opened during a demo can follow it and stop it', async ({ page }) => {
  await launcher(page);
  await page.locator('#demo-preset').selectOption('wolves_win');
  await page.locator('#btn-run-demo').click();
  await expect(page.locator('#btn-stop-demo')).toBeEnabled();

  await launcher(page);
  await expect(page.locator('#btn-stop-demo')).toBeEnabled();
  await expect(page.locator('#btn-run-demo')).toBeDisabled();
  await expect(page.locator('#demo-preset')).toHaveValue('wolves_win');
  await expect(page.locator('#demo-log')).not.toBeEmpty();
  await page.locator('#btn-stop-demo').click();
  await expect(page.locator('#demo-log')).toHaveText('Demo stopped.');
  await expect(page.locator('#btn-run-demo')).toBeEnabled();
});

test('a demo that ended with nobody there says so on return', async ({ page }) => {
  await launcher(page);
  await page.locator('#btn-run-demo').click();
  await expect(page.locator('#btn-stop-demo')).toBeEnabled();
  await page.goto('about:blank');
  await page.waitForTimeout(16_000);
  await launcher(page);
  await expect(page.locator('#demo-log')).toHaveText('Demo finished — setup looks good.');
  await expect(page.locator('#btn-run-demo')).toBeEnabled();
});

test('Quit on the game page stops a demo', async ({ page }) => {
  await launcher(page);
  await page.locator('#btn-run-demo').click();
  await expect(page.locator('#btn-stop-demo')).toBeEnabled();
  await page.goto('/loup_garou/game/index.html');
  await page.locator('#btn-abandon').click();
  await page.locator('#btn-abandon-confirm').click();
  await expect(page.locator('#view-setup')).toBeVisible();
  await launcher(page);
  await expect(page.locator('#btn-run-demo')).toBeEnabled();
});
