import type { CaptureResult } from 'posthog-js';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const site = vi.hoisted(() => ({ POSTHOG_KEY: 'phc_test' }));
const ph = vi.hoisted(() => ({
  init: vi.fn(),
  capture: vi.fn(),
  identify: vi.fn(),
  group: vi.fn(),
  reset: vi.fn(),
  stopSessionRecording: vi.fn(),
  get_distinct_id: vi.fn(() => 'anon-1'),
}));

vi.mock('@/config/site', () => ({
  get POSTHOG_KEY() {
    return site.POSTHOG_KEY;
  },
  POSTHOG_HOST: '/ingest',
  POSTHOG_UI_HOST: 'https://us.posthog.com',
}));
vi.mock('posthog-js', () => ({ default: ph }));

const { track, trackBeforeNavigation } = await import('./analytics');
const {
  __resetPostHogForTests,
  identifyBroker,
  loadPostHog,
  postHogOptions,
  resetPostHog,
  siteOf,
} = await import('./posthog');

const broker = {
  userId: 'user-1',
  workspaceId: 'ws-1',
  plan: 'essential',
  isDemo: false,
  creciStatus: 'verified',
  viewingAs: null,
};

beforeEach(() => {
  site.POSTHOG_KEY = 'phc_test';
  __resetPostHogForTests();
  vi.clearAllMocks();
});

afterEach(() => {
  delete (window as Window & { dataLayer?: unknown }).dataLayer;
});

describe('siteOf', () => {
  it.each([
    ['casvitta.com.br', 'marketplace'],
    ['www.casvitta.com.br', 'marketplace'],
    ['localhost', 'marketplace'],
    ['app.casvitta.com.br', 'app'],
    ['app.localhost', 'app'],
    ['anaribeiro.casvitta.com.br', 'landing'],
    ['admin.casvitta.com.br', 'backoffice'],
  ])('%s → %s', (host, expected) => {
    expect(siteOf(host)).toBe(expected);
  });
});

describe('PostHog through track()', () => {
  it('sends the same event and params, queued until the SDK loads', async () => {
    track({ name: 'signup_step', step: 'creci' });
    await loadPostHog();
    expect(ph.init).toHaveBeenCalledOnce();
    expect(ph.init.mock.calls[0]?.[0]).toBe('phc_test');
    expect(ph.capture).toHaveBeenCalledWith('signup_step', { step: 'creci' }, undefined);
  });

  it('sends page_view as $pageview with the URL', async () => {
    await loadPostHog();
    track({
      name: 'page_view',
      page_path: '/comprar',
      page_location: 'https://casvitta.com.br/comprar',
      page_title: 'Comprar',
      site: 'marketplace',
    });
    expect(ph.capture).toHaveBeenCalledWith(
      '$pageview',
      {
        page_path: '/comprar',
        site: 'marketplace',
        $current_url: 'https://casvitta.com.br/comprar',
        title: 'Comprar',
      },
      undefined,
    );
  });

  it('uses sendBeacon right before a full-page navigation', async () => {
    await loadPostHog();
    await trackBeforeNavigation({ name: 'begin_checkout', plan: 'pro' });
    expect(ph.capture).toHaveBeenCalledWith(
      'begin_checkout',
      { plan: 'pro' },
      { transport: 'sendBeacon', send_instantly: true },
    );
  });

  it('sends nothing without a project key (CI, e2e)', async () => {
    site.POSTHOG_KEY = '';
    track({ name: 'signup_step', step: 'creci' });
    await loadPostHog();
    expect(ph.init).not.toHaveBeenCalled();
    expect(ph.capture).not.toHaveBeenCalled();
  });
});

describe('postHogOptions', () => {
  const event = (properties: Record<string, unknown>) =>
    ({ uuid: 'e', event: '$pageview', properties }) as unknown as CaptureResult;

  it('Broker OS: masks page text and drops titles', () => {
    const options = postHogOptions('app');
    expect(options.mask_all_text).toBe(true);
    expect(options.mask_all_element_attributes).toBe(true);
    expect(options.session_recording).toMatchObject({ maskAllInputs: true, maskTextSelector: '*' });
    const before = options.before_send as (e: CaptureResult | null) => CaptureResult | null;
    const out = before(event({ title: 'Marcos T. · Leads', $el_text: 'Marcos T.', x: 1 }));
    expect(out?.properties).toEqual({ x: 1, site: 'app' });
  });

  it('marketplace: masks form inputs, keeps titles, one visitor across subdomains', () => {
    const options = postHogOptions('marketplace');
    expect(options.mask_all_text).toBe(false);
    expect(options.cross_subdomain_cookie).toBe(true);
    expect(options.person_profiles).toBe('identified_only');
    expect(options.capture_pageview).toBe(false);
    expect(options.session_recording).toEqual({ maskAllInputs: true });
    const before = options.before_send as (e: CaptureResult | null) => CaptureResult | null;
    expect(before(event({ title: 'Comprar' }))?.properties).toEqual({
      title: 'Comprar',
      site: 'marketplace',
    });
  });

  it('drops trip dates from the URLs PostHog adds to every event', () => {
    const before = postHogOptions('marketplace').before_send as (
      e: CaptureResult | null,
    ) => CaptureResult | null;
    const out = before(
      event({
        $current_url:
          'https://casvitta.com.br/viajar/hospedagem/CV-G101?entrada=2027-02-12&saida=2027-02-15&hospedes=2',
        $referrer: 'https://casvitta.com.br/hospedagens?destino=gramado&entrada=2027-02-12',
      }),
    );
    expect(out?.properties).toMatchObject({
      $current_url: 'https://casvitta.com.br/viajar/hospedagem/CV-G101?hospedes=2',
      $referrer: 'https://casvitta.com.br/hospedagens?destino=gramado',
    });
  });
});

describe('identifyBroker', () => {
  it('identifies the user by id and the workspace as a group, without personal data', async () => {
    await identifyBroker(broker);
    expect(ph.identify).toHaveBeenCalledWith('user-1', {
      creci_status: 'verified',
      is_demo: false,
    });
    expect(ph.group).toHaveBeenCalledWith('workspace', 'ws-1', {
      plan: 'essential',
      is_demo: false,
    });
  });

  it('a staff "viewing as" session stops all capture and never identifies', async () => {
    await loadPostHog();
    await identifyBroker({ ...broker, viewingAs: 'Equipe Casvitta' });
    expect(ph.identify).not.toHaveBeenCalled();
    expect(ph.stopSessionRecording).toHaveBeenCalled();
    ph.capture.mockClear();
    track({ name: 'ai_handoff_taken' });
    expect(ph.capture).not.toHaveBeenCalled();
  });

  it('resets on sign-out', async () => {
    await loadPostHog();
    resetPostHog();
    expect(ph.reset).toHaveBeenCalled();
  });
});
