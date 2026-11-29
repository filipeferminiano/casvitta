/**
 * PostHog product analytics, next to GTM/GA4 (see docs/analytics.md). Every event goes through
 * `track()` in lib/analytics.ts, which forwards it here; nothing else should call PostHog.
 *
 * - The SDK is imported lazily so it stays out of the first-paint bundle; events tracked before
 *   it loads are queued and flushed in order.
 * - Requests go through our own `/ingest` rewrite (next.config.ts), not straight to PostHog.
 * - Never on the backoffice host (admin.*), never in a staff "Ver como o cliente" session, and
 *   off when NEXT_PUBLIC_POSTHOG_KEY is empty (CI, e2e, local runs without tracking).
 * - Broker OS (app.*) pages show lead names, phones and messages: there autocapture keeps no
 *   element text or attributes, session replay masks every text node and `$pageview` has no title.
 */
import type { CaptureOptions, PostHog, PostHogConfig, Properties } from 'posthog-js';

import { POSTHOG_HOST, POSTHOG_KEY, POSTHOG_UI_HOST } from '@/config/site';

import { redactUrl } from './analytics-privacy';

export type SiteKind = 'marketplace' | 'app' | 'landing' | 'backoffice';

/** Which site a hostname serves (mirrors lib/hosts.ts at the granularity analytics needs). */
export function siteOf(hostname: string): SiteKind {
  const parts = hostname.split('.');
  const sub = parts[0] ?? '';
  if (sub === 'admin') return 'backoffice';
  if (parts.length <= 1 || ['www', 'localhost', 'casvitta'].includes(sub)) return 'marketplace';
  return sub === 'app' ? 'app' : 'landing';
}

type Queued = { name: string; props: Properties; options?: CaptureOptions };

const MAX_QUEUE = 100;
let client: PostHog | null = null;
let loading: Promise<void> | null = null;
let queue: Queued[] = [];
let suppressed = false;

/** True when this page view may send to PostHog. */
export function isPostHogEnabled(): boolean {
  if (typeof window === 'undefined' || !POSTHOG_KEY || suppressed) return false;
  return siteOf(window.location.hostname) !== 'backoffice';
}

/** Event properties PostHog adds by itself that can carry personal data on the Broker OS. */
const APP_UNSAFE_PROPS = ['title', '$title', '$el_text'] as const;

/** Properties PostHog fills from the address bar. */
const URL_PROPS = ['$current_url', '$referrer', '$initial_current_url'] as const;

/** Init options per site. Broker OS (app) keeps no page text in autocapture, replay or titles. */
export function postHogOptions(site: SiteKind): Partial<PostHogConfig> {
  const isApp = site === 'app';
  return {
    api_host: POSTHOG_HOST,
    ui_host: POSTHOG_UI_HOST,
    defaults: '2026-08-30',
    // `track('page_view')` sends `$pageview` on every route change (AnalyticsListener).
    capture_pageview: false,
    capture_pageleave: true,
    // Anonymous visitors don't create person profiles; brokers do once identified.
    person_profiles: 'identified_only',
    // Same visitor id from casvitta.com.br to app.casvitta.com.br (signup → first ad funnel).
    cross_subdomain_cookie: true,
    persistence: 'localStorage+cookie',
    mask_all_text: isApp,
    mask_all_element_attributes: isApp,
    session_recording: { maskAllInputs: true, ...(isApp ? { maskTextSelector: '*' } : {}) },
    before_send: (event) => {
      if (!event || suppressed) return null;
      event.properties = { ...event.properties, site };
      if (isApp) for (const key of APP_UNSAFE_PROPS) delete event.properties[key];
      // Trip dates (?entrada=, ?saida=) never leave the browser, in any event PostHog builds.
      for (const key of URL_PROPS) {
        const value = event.properties[key];
        if (typeof value === 'string' && value) event.properties[key] = redactUrl(value);
      }
      return event;
    },
  };
}

/** Loads and initializes the SDK once. Safe to call many times. */
export function loadPostHog(): Promise<void> {
  if (!isPostHogEnabled()) return Promise.resolve();
  if (loading) return loading;
  const site = siteOf(window.location.hostname);
  loading = import('posthog-js')
    .then(({ default: posthog }) => {
      posthog.init(POSTHOG_KEY, postHogOptions(site));
      client = posthog;
      const pending = queue;
      queue = [];
      for (const e of pending) posthog.capture(e.name, e.props, e.options);
    })
    .catch(() => {
      // Blocked or failed to load: analytics must never break the page.
      queue = [];
    });
  return loading;
}

/** Sends one event (or queues it until the SDK is ready). Returns false when disabled. */
export function capture(name: string, props: Properties, options?: CaptureOptions): boolean {
  if (!isPostHogEnabled()) return false;
  if (client) {
    client.capture(name, props, options);
    return true;
  }
  if (queue.length < MAX_QUEUE) queue.push({ name, props, ...(options ? { options } : {}) });
  void loadPostHog();
  return true;
}

export type IdentifyInput = {
  userId: string;
  workspaceId: string;
  plan: string;
  isDemo: boolean;
  creciStatus: string;
  /** Name of the staff member in a read-only "Ver como o cliente" session, if any. */
  viewingAs: string | null;
};

/**
 * Ties this browser to the signed-in broker and their workspace (PostHog group `workspace`).
 * Ids and plan facts only: never names, emails or phones. A staff "viewing as" session stops
 * all capture and replay for the rest of the page so it never counts as the customer.
 */
export async function identifyBroker(input: IdentifyInput): Promise<void> {
  if (input.viewingAs) {
    suppressed = true;
    queue = [];
    client?.stopSessionRecording();
    return;
  }
  if (!isPostHogEnabled()) return;
  await loadPostHog();
  if (!client) return;
  const workspace = { plan: input.plan, is_demo: input.isDemo };
  if (client.get_distinct_id() !== input.userId) {
    client.identify(input.userId, { creci_status: input.creciStatus, is_demo: input.isDemo });
  }
  client.group('workspace', input.workspaceId, workspace);
}

/** Forgets the broker on sign-out so the next person on this browser starts anonymous. */
export function resetPostHog(): void {
  client?.reset();
}

/** Test hook: back to a fresh, unloaded state. */
export function __resetPostHogForTests(): void {
  client = null;
  loading = null;
  queue = [];
  suppressed = false;
}
