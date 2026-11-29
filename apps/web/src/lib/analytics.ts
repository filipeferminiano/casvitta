/**
 * Analytics through Google Tag Manager (GTM container in config) and PostHog. Events are pushed
 * to `window.dataLayer` as `{ event, ...params }` (GA4 tags are configured inside GTM) and sent to
 * PostHog with the same name and params, except `page_view`, which PostHog gets as `$pageview`
 * (see docs/analytics.md). Product decision: tracking is on by default, no consent banner.
 *
 * Never put personal data in params: no names, phones, emails, CEPs or free text typed by
 * people. Ids are slugs or kinds; money is in reais (GA4 `value`) with `currency: 'BRL'`.
 */
import type { EVENT_PARAMS } from './analytics-events';
import { capture } from './posthog';

type Money = { value: number; currency: 'BRL' };

/** A stay request: counts only, never the exact dates. */
type Stay = { booking_mode: string; nights: number; guests: number };

/**
 * Every event pushed to the dataLayer, with typed params. EVENT_PARAMS (analytics-events.ts)
 * lists the same params for the GTM container; the check at the end of this file keeps both in
 * step. Exact dates never go in params: use days_ahead, nights, guests and the peak_date key.
 */
export type KnownTrackEvent =
  | {
      name: 'page_view';
      page_path: string;
      page_location: string;
      page_title: string;
      site: string;
      content_group?: string;
    }
  | {
      name: 'search';
      search_term: string;
      transaction: string;
      property_kind: string;
      has_max_price: boolean;
    }
  // TripSearch (Casvitta Viagens).
  | {
      name: 'search';
      transaction: 'stay';
      search_term: string;
      travel_tab: 'stay' | 'flight' | 'car' | 'tour' | 'insurance';
      has_dates: boolean;
      days_ahead: number;
      nights: number;
      guests: number;
      location: 'travel_home' | 'destination' | 'results';
    }
  | {
      name: 'view_search_results';
      search_term: string;
      transaction: string;
      results_count: number;
      invest_mode: boolean;
      filters: string;
    }
  | {
      name: 'view_search_results';
      transaction: 'stay';
      search_term: string;
      results_count: number;
      verified_count: number;
      partner_count: number;
      filters: string;
      peak_date: string;
    }
  | ({
      name: 'view_item';
      item_id: string;
      item_category: string;
      transaction: string;
      neighborhood: string;
      is_demo: boolean;
    } & Money)
  | ({
      name: 'view_item';
      item_id: string;
      item_category: 'stay';
      transaction: 'stay';
      neighborhood: string;
      booking_mode: string;
      source_kind: string;
      is_demo: boolean;
    } & Money)
  | { name: 'simulate_financing'; item_id: string; term_months: number; down_payment_pct: number }
  | { name: 'ask_question'; item_id: string; answered_from_record: boolean }
  | { name: 'open_assistant_chat'; item_id: string }
  | { name: 'begin_visit_booking'; item_id: string }
  | { name: 'book_visit'; item_id: string; days_ahead: number }
  | { name: 'save_search'; transaction: string }
  | { name: 'generate_lead'; lead_type: string; page_path: string; marketing_consent: boolean }
  | ({
      name: 'generate_lead';
      lead_type: 'stay_request';
      page_path: string;
      marketing_consent: boolean;
    } & Stay &
      Money)
  | { name: 'begin_signup'; location: string }
  | { name: 'select_plan'; plan: string; location: string }
  | { name: 'signup_step'; step: string }
  | { name: 'sign_up'; method: 'email'; plan: string }
  | ({ name: 'publish_ad'; channels: string; item_id: string } & Money)
  | { name: 'module_interest'; module: string }
  | { name: 'whatsapp_click'; location: string }
  // Imóveis da CAIXA (/leilao): bank-owned properties, docs/analytics.md.
  | {
      name: 'view_bank_listings';
      search_term: string;
      neighborhood: string;
      modality: string;
      results_count: number;
      filters: string;
      estimates_available: boolean;
      is_demo: boolean;
    }
  | ({
      name: 'view_bank_listing';
      item_id: string;
      item_category: string;
      modality: string;
      neighborhood: string;
      has_estimate: boolean;
      price_vs_estimate: string;
      listing_status: string;
      is_demo: boolean;
    } & Money)
  | { name: 'select_bank_listing'; item_id: string; modality: string; location: string }
  | { name: 'bank_outbound_click'; item_id: string; modality: string; target: string }
  | { name: 'bank_alert_click'; item_id: string; location: string }
  | { name: 'open_bank_listings'; location: string }
  // Casvitta Viagens (docs/plans/TRAVEL_PLAN.md §8). Travel payments are out of this milestone:
  // add_payment_info, purchase and refund are not sent (begin_checkout is the plans' Stripe step).
  | { name: 'select_content'; content_type: string; item_id: string; location: string }
  | {
      name: 'select_item';
      item_id: string;
      item_list_name: 'results' | 'destination' | 'peak_dates' | 'travel_home';
      index: number;
      source_kind: string;
      sponsored: boolean;
    }
  | {
      name: 'view_promotion';
      promotion_id: string;
      creative_slot: string;
      partner: string;
      product: 'hotel' | 'car' | 'tour' | 'flight' | 'insurance';
      placement: string;
      content_group: string;
    }
  | {
      name: 'select_promotion';
      promotion_id: string;
      creative_slot: string;
      partner: string;
      product: 'hotel' | 'car' | 'tour' | 'flight' | 'insurance';
      placement: string;
      content_group: string;
      position: number;
      price_bucket: string;
    }
  | {
      name: 'affiliate_click';
      partner: string;
      product: string;
      placement: string;
      click_id: string;
      content_group: string;
    }
  | { name: 'trip_reminders_opt_in'; item_id: string; opted: boolean }
  | {
      name: 'simulate_rental_income';
      search_term: string;
      manager: 'self' | 'company';
      property_kind: string;
    }
  | { name: 'begin_host_signup'; location: string }
  | { name: 'host_onboarding_step'; step: string; host_kind: string }
  | { name: 'host_verification_submitted'; host_kind: string; docs_count: number }
  | { name: 'host_published'; host_kind: string; booking_mode: string }
  | { name: 'connect_calendar'; platform: 'airbnb' | 'booking' | 'other' }
  | {
      name: 'respond_booking_request';
      action: 'accept' | 'decline' | 'propose_dates';
      response_minutes: number;
    }
  // Broker OS (app.*): what brokers do in the product.
  | { name: 'property_created'; property_kind: string; transaction: string }
  | { name: 'listing_published'; channel: string }
  | { name: 'ad_regenerated'; item_id: string }
  | { name: 'lead_stage_changed'; from_stage: string; to_stage: string }
  | { name: 'ai_handoff_taken' }
  | { name: 'ai_handed_back' }
  | { name: 'message_sent'; from_ai_draft: boolean }
  | { name: 'appointment_confirmed'; booked_by_ai: boolean }
  | { name: 'proposal_comparison_sent' }
  | { name: 'begin_checkout'; plan: string }
  | { name: 'plan_request'; plan: string }
  | { name: 'add_on_request'; add_on: string }
  | { name: 'add_on_changed'; add_on: string; quantity: number }
  | { name: 'plan_downgrade' };

export type TrackEvent =
  KnownTrackEvent | { name: string; [param: string]: string | number | boolean };

type DataLayerWindow = Window & { dataLayer?: Record<string, unknown>[] };

type Params = Record<string, string | number | boolean>;

/** Same event for PostHog: `page_view` is its built-in `$pageview` (web analytics, paths). */
function toPostHog(name: string, params: Params, beacon = false): void {
  const options = beacon ? { transport: 'sendBeacon' as const, send_instantly: true } : undefined;
  if (name === 'page_view') {
    const { page_location, page_title, ...rest } = params;
    capture(
      '$pageview',
      { ...rest, $current_url: page_location, ...(page_title ? { title: page_title } : {}) },
      options,
    );
    return;
  }
  capture(name, params, options);
}

/** Pushes the event to GTM's dataLayer and PostHog. Returns false on the server. */
export function track(event: TrackEvent): boolean {
  if (typeof window === 'undefined') return false;
  const w = window as DataLayerWindow;
  w.dataLayer = w.dataLayer ?? [];
  const { name, ...params } = event;
  w.dataLayer.push({ event: name, ...params });
  toPostHog(name, params as Params);
  return true;
}

/**
 * For events right before a full-page navigation (e.g. the signup handoff to the app host):
 * waits for GTM's `eventCallback`, at most `timeoutMs`, so the hit is not lost.
 */
export function trackBeforeNavigation(event: TrackEvent, timeoutMs = 1000): Promise<void> {
  if (typeof window === 'undefined') return Promise.resolve();
  const w = window as DataLayerWindow & { google_tag_manager?: unknown };
  const { name, ...params } = event;
  w.dataLayer = w.dataLayer ?? [];
  // PostHog: sendBeacon survives the navigation, no need to wait.
  toPostHog(name, params as Params, true);
  if (!w.google_tag_manager) {
    w.dataLayer.push({ event: name, ...params });
    return Promise.resolve();
  }
  return new Promise((resolve) => {
    const timer = window.setTimeout(resolve, timeoutMs);
    w.dataLayer?.push({
      event: name,
      ...params,
      eventCallback: () => {
        window.clearTimeout(timer);
        resolve();
      },
      eventTimeout: timeoutMs,
    });
  });
}

/** Reais from integer cents, for GA4 `value`. */
export const toValue = (cents: number): number => Math.round(cents) / 100;

/** Param names of one event (both variants of `search`, `view_item`… merged). */
type ParamKeys<E> = E extends { name: string } ? Exclude<keyof E, 'name'> : never;
type ListedParams = { [N in keyof typeof EVENT_PARAMS]: (typeof EVENT_PARAMS)[N][number] };
type Unlisted = {
  [E in KnownTrackEvent as E['name']]: E['name'] extends keyof ListedParams
    ? Exclude<ParamKeys<E>, ListedParams[E['name']]>
    : 'event missing from EVENT_PARAMS';
}[KnownTrackEvent['name']];
type Unknown = {
  [N in keyof ListedParams]: Exclude<
    ListedParams[N],
    ParamKeys<Extract<KnownTrackEvent, { name: N }>>
  >;
}[keyof ListedParams];
/** Fails to compile when EVENT_PARAMS and KnownTrackEvent disagree (the GTM file reads the list). */
export const EVENT_PARAMS_IN_STEP: [Unlisted | Unknown] extends [never]
  ? true
  : Unlisted | Unknown = true;
