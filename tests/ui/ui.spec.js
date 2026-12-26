import { test, expect } from '@playwright/test';
import { mkdir } from 'node:fs/promises';
import { join } from 'node:path';

const screenshotDir = join(process.cwd(), 'screenshots', 'automated');

async function capture(page, name) {
  await mkdir(screenshotDir, { recursive: true });
  await page.screenshot({
    path: join(screenshotDir, `${name}.png`),
    animations: 'disabled',
  });
}

async function playerCard(grid, name) {
  const cards = grid.locator('.player-card');
  for (let index = 0; index < await cards.count(); index++) {
    const card = cards.nth(index);
    if ((await card.locator('.player-name').textContent())?.trim() === name) return card;
  }
  throw new Error(`No target card for ${name}`);
}

// The dev server is shared across tests: start each one from setup.
test.beforeEach(async ({ page }) => {
  page.on('dialog', dialog => dialog.accept());
  await page.goto('/loup_garou/game/index.html');
  await expect(page.locator('#ws-status')).toHaveClass(/connected/);
  await expect(page.locator('#view-setup, #view-reveal, #view-night, #view-day, #view-vote, #view-game-over').locator('visible=true')).toHaveCount(1);
  if (await page.locator('#btn-abandon').isVisible()) {
    await page.locator('#btn-abandon').click();
    await page.locator('#btn-abandon-confirm').click();
    await expect(page.locator('#view-setup')).toBeVisible();
  }
});

test('launcher tabs load localized content and settings', async ({ page }) => {
  await page.goto('/loup_garou/game/launcher.html');
  await expect(page.locator('#ha-connection')).toHaveClass(/connected/);
  await expect(page.locator('.subtitle')).toHaveText('Your village game master');
  await capture(page, 'launcher-home');

  await page.getByRole('tab', { name: 'Rules' }).click();
  await expect(page.locator('#role-ref .role-row')).toHaveCount(12);
  await expect(page.locator('#tab-rules')).toContainText('The story');
  await capture(page, 'launcher-rules');

  await page.getByRole('tab', { name: 'Game setup' }).click();
  await expect(page.locator('#cfg-language')).toHaveValue('en');
  await expect(page.locator('#btn-save-config')).toHaveCount(0);

  // Each change is saved at once and confirmed beside its label.
  const output = page.locator('#cfg-audio-output');
  const state = page.locator('.field-group', { has: output }).locator('.save-state');
  await output.selectOption('ha');
  await expect(state).toHaveText('Saved');
  await capture(page, 'launcher-settings');
  await page.reload();
  await page.getByRole('tab', { name: 'Game setup' }).click();
  await expect(output).toHaveValue('ha');
  await output.selectOption('browser');
  await expect(state).toHaveText('Saved');
});

test('pass-the-phone game includes seer, werewolf, witch, day, vote, and victory', async ({ page }) => {
  const names = ['Alice', 'Bob', 'Carol', 'Dave', 'Eve'];
  const rolesByPlayer = new Map();

  await page.goto('/loup_garou/game/index.html');
  await expect(page.locator('#st-phase')).toHaveText('Prepare the village');
  await capture(page, 'game-setup-empty');

  for (const name of names) {
    await page.locator('#btn-add-player').click();
    await page.locator('#setup-player-list input').last().fill(name);
  }
  for (const [role, count] of [['werewolf', 1], ['seer', 1], ['witch', 1], ['villager', 2]]) {
    const row = page.locator(`.role-slot-row[data-role-id="${role}"]`);
    for (let i = 0; i < count; i++) await row.locator('button').nth(1).click();
  }
  await expect(page.locator('#role-total-label')).toHaveText('5 / 5 roles');
  await expect(page.locator('#btn-start-game')).toBeEnabled();
  await page.evaluate(() => window.scrollTo(0, 0));
  await capture(page, 'game-setup-filled');

  await page.locator('#btn-start-game').click();
  await expect(page.locator('#view-reveal')).toBeVisible();
  for (let index = 0; index < names.length; index++) {
    const name = names[index];
    await expect(page.locator('#reveal-player-label')).toHaveText(name, { timeout: 10_000 });
    if (index === 0) await capture(page, 'role-reveal-handoff');

    await page.locator('#reveal-card').click();
    await expect(page.locator('#reveal-card')).toHaveClass(/flipped/);
    await expect(page.locator('#btn-reveal-seen')).toBeVisible();
    const role = (await page.locator('.reveal-role-name').textContent())?.trim();
    rolesByPlayer.set(name, role);
    if (index === 0) await capture(page, 'role-reveal-card');
    if (role === 'Werewolf') await capture(page, 'role-reveal-werewolf');
    await page.locator('#btn-reveal-seen').click();
  }

  const werewolf = [...rolesByPlayer].find(([, role]) => role === 'Werewolf')?.[0];
  expect(werewolf, 'the role shuffle should assign one werewolf').toBeTruthy();
  await expect(page.locator('#view-night')).toBeVisible();
  // Seer investigates the werewolf, then privately acknowledges the result.
  await expect(page.locator('#night-action')).toBeVisible({ timeout: 15_000 });
  await expect(page.locator('#na-role-name')).toHaveText('Seer');
  await (await playerCard(page.locator('#na-grid'), werewolf)).click();
  await page.locator('#btn-na-confirm').click();
  await expect(page.locator('#night-seer')).toBeVisible();
  await expect(page.locator('#seer-role')).toHaveText('Werewolf');
  await capture(page, 'seer-result');
  await page.locator('#btn-seer-ack').click();

  // Wolves select a non-wolf, keeping the game alive for the Witch/day flow.
  await expect(page.locator('#night-action')).toBeVisible({ timeout: 15_000 });
  await expect(page.locator('#na-role-name')).toHaveText('Werewolf');
  const wolfVictim = names.find(name => name !== werewolf);
  await (await playerCard(page.locator('#na-grid'), wolfVictim)).click();
  await expect(page.locator('#btn-na-confirm')).toBeEnabled();
  await capture(page, 'werewolf-target');
  await page.locator('#btn-na-confirm').click();

  // Witch sees the pending victim; inspect poison targeting, then save instead.
  await expect(page.locator('#night-action')).toBeVisible({ timeout: 15_000 });
  await expect(page.locator('#na-role-name')).toHaveText('Witch');
  await expect(page.locator('#na-prompt')).toHaveText("Manage your potions.");
  await expect(page.locator('#na-victim')).toContainText(wolfVictim);
  await expect(page.locator('#witch-save-btn')).toBeEnabled();
  await expect(page.locator('#na-grid .player-card')).toHaveCount(0);
  await capture(page, 'witch-wake');

  await page.locator('#witch-poison-btn').click();
  await expect(page.locator('#na-grid .player-card')).toHaveCount(4);
  await capture(page, 'witch-poison-targets');
  await page.locator('#witch-poison-btn').click();

  await page.locator('#witch-save-btn').click();
  await expect(page.locator('#witch-save-btn')).toHaveClass(/active/);
  await capture(page, 'witch-save-selected');
  await page.locator('#btn-na-confirm').click();

  // Saving the victim yields a no-death morning, then the village votes out the wolf.
  await expect(page.locator('#view-day')).toBeVisible({ timeout: 15_000 });
  await expect(page.locator('#day-announcement')).toContainText('no one was harmed');
  await capture(page, 'day-no-death');
  await page.locator('#btn-day-vote').click();
  await expect(page.locator('#view-vote')).toBeVisible();
  await expect(page.locator('#vote-ballot')).toBeVisible();
  await capture(page, 'village-vote');

  for (let turn = 0; turn < names.length; turn++) {
    // The last ballot stays up until the server opens the next one.
    await expect(page.locator('#vote-progress')).toHaveText(`Votes: ${turn} of ${names.length}`);
    const voter = (await page.locator('#vote-voter-name').textContent())?.trim();
    const target = voter === werewolf ? names.find(name => name !== werewolf) : werewolf;
    await (await playerCard(page.locator('#vote-grid'), target)).click();
    await page.locator('#btn-vote-confirm').click();
  }

  await expect(page.locator('#view-game-over')).toBeVisible({ timeout: 15_000 });
  await expect(page.locator('#go-msg')).toContainText('village wins');
  await capture(page, 'game-over-village');

  await page.locator('#btn-restart').click();
  await expect(page.locator('#view-setup')).toBeVisible();
  await expect(page.locator('#setup-player-list input')).toHaveCount(names.length);
});

test('a game needs a wolf before it can start', async ({ page }) => {
  await page.goto('/loup_garou/game/index.html');
  for (const name of ['Alice', 'Bob', 'Carol']) {
    await page.locator('#btn-add-player').click();
    await page.locator('#setup-player-list input').last().fill(name);
  }
  const stepper = role => page.locator(`.role-slot-row[data-role-id="${role}"] button`);
  await stepper('minion').nth(1).click();
  for (let i = 0; i < 2; i++) await stepper('villager').nth(1).click();
  await expect(page.locator('#setup-hint')).toHaveText('Add a Werewolf or an Alpha Wolf.');
  await expect(page.locator('#btn-start-game')).toBeDisabled();

  await stepper('minion').nth(0).click();
  await stepper('alpha_wolf').nth(1).click();
  await expect(page.locator('#btn-start-game')).toBeEnabled();
});

test('a wrong name is marked on its own field', async ({ page }) => {
  await page.goto('/loup_garou/game/index.html');
  const inputs = page.locator('#setup-player-list input');
  for (const name of ['Alice', 'alice ', '']) {
    await page.locator('#btn-add-player').click();
    await inputs.last().fill(name);
  }
  const hint = page.locator('#setup-hint');
  await expect(hint).toHaveText('Names must be unique.');
  await expect(hint).toHaveAttribute('data-tone', 'error');
  await expect(inputs.nth(0)).not.toHaveAttribute('aria-invalid', 'true');
  await expect(inputs.nth(1)).toHaveAttribute('aria-invalid', 'true');
  // A name still to type is not a mistake.
  await expect(inputs.nth(2)).not.toHaveAttribute('aria-invalid', 'true');

  await inputs.nth(1).fill('Bob');
  await expect(inputs.nth(1)).not.toHaveAttribute('aria-invalid', 'true');
  await expect(hint).toHaveText('Every player needs a name.');
  await expect(hint).not.toHaveAttribute('data-tone', 'error');
});

test('the lights picker works from the keyboard', async ({ page }) => {
  // The dev server has no lights: answer get_entities for it.
  const lights = ['Hall', 'Kitchen', 'Lounge'].map(name => (
    { entity_id: `light.${name.toLowerCase()}`, name, area: null, state: 'on' }));
  await page.routeWebSocket(/loup_garou\/ws/, ws => {
    const server = ws.connectToServer();
    ws.onMessage(message => {
      if (JSON.parse(message).cmd !== 'get_entities') return server.send(message);
      ws.send(JSON.stringify({ type: 'entities', data: { speakers: [], lights } }));
    });
  });
  await page.goto('/loup_garou/game/launcher.html');
  await page.locator('#tab-btn-config').click();
  const option = name => page.getByRole('option', { name });
  const picker = page.locator('#cfg-lights-field');
  await picker.focus();
  await page.keyboard.press('ArrowDown');
  await expect(page.locator('#cfg-lights-search')).toBeFocused();
  await page.keyboard.press('ArrowDown');
  await expect(option('Hall')).toBeFocused();
  await page.keyboard.press('End');
  await expect(option('Lounge')).toBeFocused();
  await page.keyboard.press('ArrowUp');
  await page.keyboard.press('Enter');
  await expect(option('Kitchen')).toHaveAttribute('aria-selected', 'true');
  await expect(option('Kitchen')).toBeFocused();
  // Ticking a light leaves the list open for the next one.
  await option('Hall').click();
  await expect(option('Hall')).toHaveAttribute('aria-selected', 'true');
  await expect(page.locator('#cfg-lights-panel')).toBeVisible();
  // The whole list is one Tab stop.
  await expect(page.locator('#cfg-lights-list [tabindex="0"]')).toHaveCount(1);

  await page.keyboard.press('Escape');
  await expect(picker).toBeFocused();
  const remove = page.getByRole('button', { name: 'Kitchen' });
  const box = await remove.boundingBox();
  expect(Math.min(box.width, box.height)).toBeGreaterThanOrEqual(44);
  await remove.focus();
  await page.keyboard.press('Enter');
  await expect(remove).toHaveCount(0);
  await expect(page.locator('#cfg-lights-panel')).toBeHidden();
  await expect(picker).toBeFocused();
});

test('a reload in the middle of a vote carries on from the open ballot', async ({ page }) => {
  const names = ['Alice', 'Bob', 'Carol', 'Dave'];
  await page.goto('/loup_garou/game/index.html');
  for (const name of names) {
    await page.locator('#btn-add-player').click();
    await page.locator('#setup-player-list input').last().fill(name);
  }
  for (const [role, count] of [['werewolf', 1], ['villager', 3]]) {
    const row = page.locator(`.role-slot-row[data-role-id="${role}"]`);
    for (let i = 0; i < count; i++) await row.locator('button').nth(1).click();
  }
  await page.locator('#btn-start-game').click();
  for (const name of names) {
    await expect(page.locator('#reveal-player-label')).toHaveText(name);
    await page.locator('#reveal-card').click();
    await page.locator('#btn-reveal-seen').click();
  }

  // Nobody is eaten; the reload lands back on the same turn.
  await expect(page.locator('#na-role-name')).toHaveText('Werewolf');
  await page.reload();
  await expect(page.locator('#na-role-name')).toHaveText('Werewolf');
  await page.locator('#btn-na-skip').click();

  await page.locator('#btn-day-vote').click();
  await expect(page.locator('#vote-progress')).toHaveText('Votes: 0 of 4');
  await (await playerCard(page.locator('#vote-grid'), 'Carol')).click();
  await page.locator('#btn-vote-confirm').click();
  await expect(page.locator('#vote-progress')).toHaveText('Votes: 1 of 4');

  await page.reload();
  await expect(page.locator('#vote-voter-name')).toHaveText('Bob');
  await expect(page.locator('#vote-progress')).toHaveText('Votes: 1 of 4');

  // Quitting asks first; Keep playing changes nothing.
  await page.locator('#btn-abandon').click();
  await expect(page.locator('#abandon-sheet')).toBeVisible();
  await expect(page.locator('#btn-abandon-keep')).toBeFocused();
  for (let i = 0; i < 4; i++) {
    await page.keyboard.press('Tab');
    const outside = await page.evaluate(() => Boolean(document.activeElement.closest('header, main')));
    expect(outside, 'Tab stays out of the game behind').toBe(false);
  }
  await page.keyboard.press('Escape');
  await expect(page.locator('#abandon-sheet')).toBeHidden();
  await expect(page.locator('#btn-abandon')).toBeFocused();
  await page.locator('#btn-abandon').click();
  await page.locator('#btn-abandon-keep').click();
  await expect(page.locator('#abandon-sheet')).toBeHidden();
  await expect(page.locator('#vote-progress')).toHaveText('Votes: 1 of 4');

  // Quitting for real returns to setup.
  await page.locator('#btn-abandon').click();
  await page.locator('#btn-abandon-confirm').click();
  await expect(page.locator('#view-setup')).toBeVisible();
});

test('the bottom bar steps aside while the keyboard is open', async ({ page }) => {
  const dock = page.locator('#view-setup .dock');
  await page.locator('#btn-add-player').click();
  await expect(page.locator('#setup-player-list input').last()).toBeFocused();
  // No on-screen keyboard yet (desktop): the bar stays.
  await expect(dock).toBeVisible();

  // A phone keyboard shrinks the visible screen by about 300px.
  await page.setViewportSize({ width: 390, height: 544 });
  await expect(dock).toBeHidden();
  // Closing the keyboard brings it back, even with the field still focused.
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(dock).toBeVisible();
  await expect(page.locator('#setup-player-list input').last()).toBeFocused();
});
