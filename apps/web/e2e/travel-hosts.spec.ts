import { expect, test, type APIRequestContext, type Page } from '@playwright/test';

/**
 * Casvitta Viagens, the host's side (TR-C): landing → account by e-mail link → onboarding on the
 * app host; the demo broker host's requests, calendar and iCal. Runs against the e2e API (fake
 * adapters, demo seed) with the dev outbox for sign-in links.
 */
const port = process.env.E2E_PORT ?? '3100';
const market = (path: string) => `http://localhost:${port}${path}`;
const app = (path: string) => `http://app.localhost:${port}${path}`;
const run = Date.now();

test.skip(({ isMobile }) => isMobile, 'The host app is a desktop tool (1440 px boards).');
test.describe.configure({ mode: 'serial' });

const HISTORY = 'e2e.dataLayer';
test.beforeEach(async ({ context }) => {
  // dataLayer history in sessionStorage per origin, as in travel.spec.ts.
  await context.addInitScript((key) => {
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
const events = async (page: Page, name: string) =>
  (
    await page.evaluate(
      (key) => JSON.parse(sessionStorage.getItem(key) ?? '[]') as Record<string, unknown>[],
      HISTORY,
    )
  ).filter((e) => e.event === name);

async function lastLink(request: APIRequestContext, to: string): Promise<string> {
  for (let i = 0; i < 20; i++) {
    const mails = (await (
      await request.get(market(`/api/v1/dev/outbox?to=${encodeURIComponent(to)}`))
    ).json()) as { text: string }[];
    const match = mails.at(-1)?.text.match(/http:\/\/[^\s]+\/entrar\/confirmar#t=[^\s]+/);
    if (match) return match[0];
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error(`no email for ${to}`);
}

async function signInAsHost(page: Page, request: APIRequestContext, email: string, name?: string) {
  await page.goto(market('/viajar/anunciar/cadastro'));
  await page.waitForLoadState('networkidle');
  if (!name) await page.getByRole('button', { name: 'Já tenho conta na Casvitta' }).click();
  else await page.getByLabel('Seu nome').fill(name);
  await page.getByLabel('Seu e-mail').fill(email);
  await page.getByRole('button', { name: 'Receber o link' }).click();
  await expect(page.getByText('Confira seu e-mail')).toBeVisible();
  await page.goto(await lastLink(request, email));
  await page.waitForURL(/app\.localhost:\d+\/viagens\/cadastro/);
}

test('hosts landing: who can list, and protected booking only as "em breve"', async ({ page }) => {
  await page.goto(market('/viajar/anunciar'));
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Anuncie sua hospedagem');
  await expect(page.getByText('Verificação: CNPJ e Cadastur')).toBeVisible();
  const table = page.getByRole('table', { name: 'Pedidos pelo WhatsApp e reserva protegida' });
  await expect(table.getByText('em breve', { exact: true })).toHaveCount(5);
  await expect(table.getByText('3% do anfitrião')).toHaveCount(0); // no fee promised
  await page.getByRole('link', { name: 'Anunciar minha hospedagem' }).first().click();
  await expect(page).toHaveURL(/\/viajar\/anunciar\/cadastro$/);
  expect((await events(page, 'begin_host_signup')).at(-1)).toMatchObject({
    location: 'hosts_landing',
  });
});

test('a new owner: account, documents, stay, prices; publishing waits for verification', async ({
  page,
  request,
}) => {
  await signInAsHost(page, request, `anfitriao.${run}@casvitta.test`, 'Marina Souza');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Cadastro de anfitrião');
  expect((await events(page, 'host_onboarding_step')).at(-1)).toMatchObject({ step: 'who' });

  await page.getByRole('radio', { name: 'Proprietário' }).check();
  await page.getByLabel('Nome que o hóspede vê').fill('Marina S.');
  await page.getByLabel('WhatsApp para os pedidos').fill('(54) 99999-0000');
  await page.getByRole('button', { name: 'Continuar' }).click();

  await expect(page.getByRole('heading', { name: 'Verificação' })).toBeVisible();
  const pdf = { name: 'doc.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4') };
  await page.getByLabel('Documento do responsável (RG ou CNH)').setInputFiles(pdf);
  await expect(page.getByText('Enviado: doc.pdf')).toHaveCount(1);
  await page.getByLabel('Comprovante de titularidade').setInputFiles(pdf);
  await expect(page.getByText('Enviado: doc.pdf')).toHaveCount(2);
  await page.getByRole('button', { name: 'Enviar para verificação' }).click();
  await expect(page.getByRole('heading', { name: 'Hospedagem' })).toBeVisible();
  expect((await events(page, 'host_verification_submitted')).at(-1)).toMatchObject({
    host_kind: 'owner',
    docs_count: 2,
  });

  await page.getByLabel('Destino').click();
  await page.getByRole('option', { name: 'Gramado, RS' }).click();
  await page.getByLabel('Título').fill('Chalé com lareira no Planalto');
  await page
    .getByLabel('Descrição')
    .fill('Chalé de madeira com lareira, vista para o vale e café da manhã incluso.');
  await page.getByRole('button', { name: 'Continuar' }).click();

  await expect(page.getByRole('heading', { name: 'Calendário' })).toBeVisible();
  await page.getByRole('button', { name: 'Fazer depois' }).click();
  await expect(page.getByRole('heading', { name: 'Preços' })).toBeVisible();
  await page.getByLabel('Diária padrão').fill('45000'); // cash-register input: R$ 450,00
  await page.getByRole('button', { name: 'Continuar' }).click();

  await expect(page.getByRole('heading', { name: 'Recebimento' })).toBeVisible();
  await expect(page.getByText('Em breve')).toBeVisible();
  await page.getByRole('button', { name: 'Publicar hospedagem' }).click();
  await expect(page.getByText('Aguardando a verificação dos seus documentos')).toBeVisible();
  expect(await events(page, 'host_published')).toHaveLength(0);
});

test('the demo broker host: requests, calendar and the iCal export', async ({ page, request }) => {
  await signInAsHost(page, request, 'renato@demo.casvitta.invalid');
  const nav = page.getByRole('navigation').filter({ hasText: 'Viagens' });
  await nav.getByRole('link', { name: 'Pedidos' }).click();
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Pedidos de reserva');
  await expect(page.getByText('Conflito: airbnb')).toBeVisible();

  const panel = page.getByRole('region', { name: /Lucas M\. · CV-U124/ });
  await expect(panel.getByText('Datas livres no calendário')).toBeVisible();
  await panel.getByRole('button', { name: 'Aceitar e reservar as datas por 24 h' }).click();
  await expect(panel.getByText('Contrato enviado')).toBeVisible();
  expect((await events(page, 'respond_booking_request')).at(-1)).toMatchObject({
    action: 'accept',
  });
  await panel.getByRole('button', { name: 'Registrar sinal' }).click();
  await expect(panel.getByText('Sinal registrado')).toBeVisible();

  await page.goto(app('/viagens/hospedagens/CV-U124'));
  await expect(
    page.getByRole('heading', { name: 'Temporada · calendário e preços' }),
  ).toBeVisible();
  await page.getByRole('button', { name: 'Próximo mês' }).click();
  await expect(page.locator('[data-day="2026-12-27"]')).toHaveAttribute('data-block', 'casvitta');
  await expect(page.locator('[data-day="2026-12-27"]')).toContainText('Casvitta · VP-DEMO01');
  expect((await events(page, 'page_view')).at(-1)).toMatchObject({ content_group: 'app_travel' });

  const ics = await request.get(market('/ical/demo-cv-u124.ics'));
  expect(ics.status()).toBe(200);
  const text = await ics.text();
  expect(text).toContain('BEGIN:VCALENDAR');
  expect(text).toContain('DTSTART;VALUE=DATE:20261227');
  expect(text).not.toContain('Lucas');
});
