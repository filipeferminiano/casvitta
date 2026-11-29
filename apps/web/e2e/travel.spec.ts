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

/** Waits until React hydrated an element (by default the search form): its handlers are attached. */
const hydrated = (page: Page, selector = 'form[role="search"]') =>
  page.waitForFunction((sel) => {
    const element = document.querySelector(sel);
    return Boolean(element && Object.keys(element).some((key) => key.startsWith('__reactProps')));
  }, selector);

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

const lastPageView = async (page: Page) => (await events(page, 'page_view')).at(-1);
const robots = (page: Page) =>
  page.evaluate(
    () => document.querySelector('meta[name="robots"]')?.getAttribute('content') ?? null,
  );

test.describe('destination, results, peak dates and stays', () => {
  test('destination page: figures, price by month with a table, stays', async ({ page }) => {
    await page.goto(market('/viajar/rs/gramado'));
    await expect(page.getByRole('heading', { level: 1 })).toContainText('Onde ficar em Gramado');
    await expect(page.getByText('de anfitriões verificados')).toBeVisible();
    // The chart has a table alternative.
    await expect(page.getByRole('table', { name: /Preço da diária mês a mês/ })).toBeAttached();
    const stays = page.getByRole('region', { name: 'Hospedagens em Gramado' });
    await expect(stays.getByRole('listitem')).toHaveCount(3);
    expect(await lastPageView(page)).toMatchObject({ content_group: 'travel_destination' });
    expect(await robots(page)).toBeNull(); // 12 verified stays: indexable

    // Below the threshold: no medians, noindex, still useful.
    await page.goto(market('/viajar/sc/florianopolis'));
    await expect(
      page.getByText(/Mostramos a diária mediana quando há pelo menos 10/),
    ).toBeVisible();
    expect(await robots(page)).toContain('noindex');
  });

  test('results → stay → request → WhatsApp, with the events', async ({ page }) => {
    await page.goto(
      market('/viajar/sp/ubatuba/hospedagens?entrada=2027-03-08&saida=2027-03-12&hospedes=3'),
    );
    await hydrated(page);
    expect(await robots(page)).toContain('noindex'); // dates: canonical to the destination
    await expect(page.locator('link[rel="canonical"]')).toHaveAttribute(
      'href',
      /\/viajar\/sp\/ubatuba$/,
    );
    const results = (await events(page, 'view_search_results')).at(-1)!;
    expect(results).toMatchObject({
      transaction: 'stay',
      search_term: 'ubatuba',
      partner_count: 0,
    });
    expect(results.verified_count).toBeGreaterThan(0);
    expect(await lastPageView(page)).toMatchObject({
      content_group: 'travel_results',
      page_path: '/viajar/sp/ubatuba/hospedagens?hospedes=3',
    });

    // The card's title link (the map has a pin link with the same name).
    await page.locator('article').getByRole('link', { name: 'Apartamento perto da praia' }).click();
    await expect(page).toHaveURL(/\/viajar\/hospedagem\/CV-U118\?entrada=2027-03-08/);
    expect((await events(page, 'select_item')).at(-1)).toMatchObject({
      item_id: 'CV-U118',
      item_list_name: 'results',
      source_kind: 'verified_host',
      sponsored: 'false',
    });
    await expect(page.getByText('CRECI-SP 990.002-F').first()).toBeVisible();
    const viewItem = (await events(page, 'view_item')).at(-1)!;
    expect(viewItem).toMatchObject({
      item_id: 'CV-U118',
      item_category: 'stay',
      booking_mode: 'whatsapp_request',
      currency: 'BRL',
    });
    expect(viewItem.value).toBeGreaterThan(0);

    await hydrated(page, 'aside button');
    await page.getByRole('button', { name: 'Pedir reserva no WhatsApp' }).click();
    await page.getByLabel('Seu nome').fill('Júlia P.');
    await page.getByLabel('Seu WhatsApp').fill('(11) 92740-8912');
    await page.getByRole('checkbox').click();
    await page.getByRole('button', { name: 'Enviar pedido' }).click();
    await expect(page).toHaveURL(/\/viajar\/pedido\/VP-/);
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Pedido enviado ao anfitrião');
    expect(await robots(page)).toContain('noindex');
    expect((await events(page, 'generate_lead')).at(-1)).toMatchObject({
      lead_type: 'stay_request',
      booking_mode: 'whatsapp_request',
      nights: 4,
      guests: 3,
      marketing_consent: false,
    });
    const wa = page.getByRole('link', { name: 'Abrir conversa no WhatsApp' });
    await expect(wa).toHaveAttribute('href', /wa\.me\/5512900000102\?text=.*CV-U118/);
    await page.evaluate(() => {
      const link = document.querySelector<HTMLAnchorElement>('a[href*="wa.me/"]')!;
      link.addEventListener('click', (e) => e.preventDefault());
      link.click();
    });
    expect((await events(page, 'whatsapp_click')).at(-1)).toMatchObject({
      location: 'stay_request',
    });
    expect(await lastPageView(page)).toMatchObject({ content_group: 'trip' });
    await expectNoPersonalData(page);
  });

  test('peak dates: states, package prices and the peak_date param', async ({ page }) => {
    await page.goto(market('/viajar/sp/ubatuba/reveillon'));
    await expect(page.getByRole('heading', { level: 1 })).toHaveText(
      'Réveillon em Ubatuba: hospedagens livres',
    );
    await expect(page.getByText('Últimas datas').first()).toBeVisible();
    await expect(page.getByText('Livre a partir de 06/01')).toBeVisible();
    await expect(page.getByText('/ pacote 6 noites').first()).toBeVisible();
    expect((await events(page, 'view_search_results')).at(-1)).toMatchObject({
      peak_date: 'reveillon',
    });
    expect(await lastPageView(page)).toMatchObject({ content_group: 'travel_peak_dates' });
  });

  test('an unverified host: not in search, requests blocked, noindex', async ({ page }) => {
    await page.goto(market('/viajar/rs/gramado/hospedagens'));
    await expect(page.getByRole('link', { name: 'Apartamento no centro' })).toHaveCount(0);
    await page.goto(market('/viajar/hospedagem/CV-G190?entrada=2027-03-08&saida=2027-03-12'));
    await expect(page.getByText('Anúncio aguardando verificação')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Pedir reserva no WhatsApp' })).toHaveCount(0);
    expect(await robots(page)).toContain('noindex');
  });

  test('safety guide and the travel sitemap', async ({ page, request }) => {
    await page.goto(market('/viajar/seguranca'));
    await expect(page.getByRole('heading', { level: 1 })).toHaveText(
      'Como alugar temporada sem cair em golpe',
    );
    await expect(page.getByText('Caí num golpe. E agora?')).toBeVisible();
    // Legal statements the owner hasn't confirmed (config/travel-legal.ts) are not shown.
    await expect(page.getByText('Tema 1.443')).toHaveCount(0);
    expect(await lastPageView(page)).toMatchObject({ content_group: 'travel_guide' });
    const xml = await (await request.get(market('/sitemaps/viajar.xml'))).text();
    expect(xml).toContain('/viajar/rs/gramado</loc>');
    expect(xml).toContain('/viajar/sp/ubatuba/reveillon</loc>');
    expect(xml).not.toContain('CV-G190');
    expect(xml).not.toContain('/viajar/sc/florianopolis</loc>'); // below the content threshold
  });
});
