import { expect, test, type Page } from '@playwright/test';

import { personalDataIn } from '../src/lib/analytics-privacy';

/**
 * Casvitta Viagens (docs/plans/TRAVEL_PLAN.md). The e2e API runs with TRAVEL_PUBLIC and the travel
 * demo (TRAVEL_INCLUDE_DEMO); the web is built with 'travel' in NEXT_PUBLIC_LIVE (make e2e).
 */
const port = process.env.E2E_PORT ?? '3100';
const market = (path: string) => `http://localhost:${port}${path}`;

type Layer = Record<string, unknown>[];
const HISTORY = 'e2e.dataLayer';

/**
 * Every dataLayer push of the tab, kept in sessionStorage so events sent right before a full page
 * load (a 404, the partner redirect) can still be checked.
 */
test.beforeEach(async ({ page }) => {
  await page.addInitScript((key) => {
    const w = window as unknown as { dataLayer?: unknown[] };
    const layer = (w.dataLayer = w.dataLayer ?? []);
    const push = layer.push.bind(layer);
    layer.push = (...items: unknown[]) => {
      const saved = JSON.parse(sessionStorage.getItem(key) ?? '[]') as unknown[];
      sessionStorage.setItem(key, JSON.stringify([...saved, ...items]));
      return push(...items);
    };
  }, HISTORY);
});

const dataLayer = (page: Page) =>
  page.evaluate((key) => JSON.parse(sessionStorage.getItem(key) ?? '[]') as Layer, HISTORY);
const events = async (page: Page, name: string) =>
  (await dataLayer(page)).filter((e) => e.event === name);

/** Waits until React hydrated the search form (its submit handler is attached). */
const hydrated = (page: Page) =>
  page.waitForFunction(() => {
    const form = document.querySelector('form[role="search"]');
    return Boolean(form && Object.keys(form).some((key) => key.startsWith('__reactProps')));
  });

/** No email, phone, CPF/CNPJ, document number or exact date in any param. */
async function expectNoPersonalData(page: Page) {
  for (const entry of await dataLayer(page)) {
    if (typeof entry.event !== 'string' || entry.event.startsWith('gtm.')) continue;
    expect(personalDataIn(entry), JSON.stringify(entry)).toEqual([]);
  }
}

test.describe('travel home', () => {
  test('"Viajar · Novo" in the header opens the travel home', async ({ page, isMobile }) => {
    await page.goto(market('/'));
    await page.waitForLoadState('networkidle');
    if (isMobile) await page.getByRole('button', { name: 'Abrir menu' }).click();
    const travel = page.getByRole('link', { name: /^Viajar/ }).filter({ visible: true });
    await expect(travel).toContainText('Novo');
    await travel.click();
    await expect(page).toHaveURL(/\/viajar$/);
    await expect(page.getByRole('heading', { level: 1 })).toHaveText(
      'Viaje com quem é verificado.',
    );
    if (isMobile) {
      // The menu closes on navigation: open it again once the new page is interactive.
      await hydrated(page);
      const menu = page.getByRole('button', { name: /menu/ });
      await expect(async () => {
        if ((await menu.getAttribute('aria-expanded')) !== 'true') await menu.click();
        await expect(menu).toHaveAttribute('aria-expanded', 'true', { timeout: 500 });
      }).toPass();
    }
    await expect(travel.first()).toHaveAttribute('aria-current', 'page');

    expect(await events(page, 'select_content')).toEqual([
      expect.objectContaining({
        content_type: 'nav',
        item_id: 'viajar',
        location: isMobile ? 'mobile_menu' : 'header',
      }),
    ]);
    const views = await events(page, 'page_view');
    expect(views.at(-1)).toMatchObject({ page_path: '/viajar', content_group: 'travel_home' });
    // The main home's search box is unchanged: Comprar and Alugar only.
    await page.goto(market('/'));
    await expect(page.getByRole('button', { name: 'Buscar hospedagem' })).toHaveCount(0);
  });

  test('shows the demo destinations, peak dates and regions', async ({ page }) => {
    await page.goto(market('/viajar'));
    const trending = page.getByRole('region', { name: 'Destinos em alta' });
    await expect(trending.getByRole('listitem')).toHaveCount(4);
    await expect(trending.getByText('Gramado, RS')).toBeVisible();
    await expect(trending.getByText('Demonstrativo').first()).toBeVisible();
    await expect(page.getByRole('cell', { name: '27/12/2026–02/01/2027' })).toBeVisible();
    const regions = page.getByRole('region', { name: 'Destinos por região' });
    await expect(regions.getByRole('link', { name: 'Alter do Chão' })).toHaveAttribute(
      'href',
      '/viajar/pa/alter-do-chao',
    );
    // Protected booking is not offered in this milestone.
    await expect(page.getByText(/reserva protegida/i)).toHaveCount(0);

    await page.getByRole('link', { name: /^Serra e frio/ }).click();
    await expect(page).toHaveURL(/\?tipo=serra#destinos$/);
    await expect(regions.getByRole('link')).toHaveText(['Campos do Jordão', 'Gramado']);
  });

  test('TripSearch sends `search` with counts only and opens the results', async ({ page }) => {
    await page.goto(market('/viajar'));
    await hydrated(page);
    const search = page.getByRole('search');
    await search.getByLabel('Destino').fill('Atlântida');
    await search.getByRole('button', { name: 'Buscar hospedagem' }).click();
    await expect(
      search.getByText('Ainda não temos “Atlântida”. Escolha um destino da lista.'),
    ).toBeVisible();
    expect((await events(page, 'search')).at(-1)).toMatchObject({
      search_term: 'free_text',
      transaction: 'stay',
      travel_tab: 'stay',
      has_dates: false,
      location: 'travel_home',
    });

    await search.getByLabel('Destino').fill('gramado');
    await search.getByLabel('Entrada').fill('2027-07-20');
    await search.getByLabel('Saída').fill('2027-07-16');
    await search.getByRole('button', { name: 'Buscar hospedagem' }).click();
    await expect(
      search.getByText('A saída precisa ser depois da entrada.', { exact: false }),
    ).toBeVisible();
    expect(await events(page, 'search')).toHaveLength(1); // a date error searches nothing

    await search.getByLabel('Saída').fill('2027-07-24');
    await search.getByLabel('Hóspedes').selectOption('3');
    await search.getByRole('button', { name: 'Aceita pet' }).click();
    await search.getByRole('button', { name: 'Buscar hospedagem' }).click();
    await expect(page).toHaveURL(
      /\/viajar\/rs\/gramado\/hospedagens\?entrada=2027-07-20&saida=2027-07-24&hospedes=3&pet=1$/,
    );
    const sent = (await events(page, 'search')).at(-1)!;
    expect(sent).toMatchObject({
      search_term: 'gramado',
      has_dates: true,
      nights: 4,
      guests: 3,
      location: 'travel_home',
    });
    expect(sent.days_ahead).toBeGreaterThan(0);
    await expectNoPersonalData(page);
  });
});
