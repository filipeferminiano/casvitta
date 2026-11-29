# Analytics (Google Tag Manager → GA4, and PostHog)

The web app loads the GTM container `NEXT_PUBLIC_GTM_ID` (default `GTM-KT3NQN2G`) on every host:
marketplace, Broker OS (`app.`) and landing pages (`{slug}.`). The code only pushes events to
`window.dataLayer` as `{ event: '<name>', ...params }`. GA4 itself is configured inside GTM.

- Helper: `apps/web/src/lib/analytics.ts` (`track`, `trackBeforeNavigation`, `toValue`).
- Page views and generic clicks: `apps/web/src/components/AnalyticsListener.tsx`.
- Script tags: `apps/web/src/components/GoogleTagManager.tsx`.
- Consent: product decision (Nov 2026), tracking is on by default. Consent Mode v2 defaults are
  set to `granted` and there is no banner.
- CI and e2e builds set `NEXT_PUBLIC_GTM_ID=''`, so no test traffic reaches GA4. The dataLayer
  still receives events, which the e2e tests check.

## Privacy rules for event params

- No names, phones, emails, CEPs or free-text messages. Ids are listing slugs, kinds or plan keys.
- `search_term` is the place typed in the search box (a neighborhood or city).
- Money goes in `value` in reais with `currency: 'BRL'` (GA4 convention).
- No exact dates (travel): use `days_ahead`, `nights`, `guests` (counts) and the `peak_date` key.
  `page_view` drops `entrada`/`saida` from `page_path` and `page_location`
  (`lib/analytics-privacy.ts`). No guest or host names, documents, CPF/CNPJ or Cadastur numbers.
  `apps/web/e2e/travel.spec.ts` fails if any param matches an email, phone, CPF/CNPJ, a run of 9+
  digits or a date.
- On the Broker OS host `page_title` is empty, because titles can contain lead names.

## Events

| Event | When | Params |
|---|---|---|
| `page_view` | Every route change, on all hosts | `page_path`, `page_location`, `page_title`, `site` (`marketplace`/`app`/`landing`), `content_group` (travel pages, below) |
| `search` | Home search submitted | `search_term`, `transaction`, `property_kind`, `has_max_price` |
| `view_search_results` | /comprar or /alugar shown, and on every filter change | `search_term`, `transaction`, `results_count`, `invest_mode`, `filters` |
| `save_search` | "Salvar busca" | `transaction` |
| `view_item` | Property page opened | `item_id`, `item_category`, `transaction`, `neighborhood`, `is_demo`, `value`, `currency` |
| `simulate_financing` | First change in a financing simulator | `item_id` (`home` on the home page), `term_months`, `down_payment_pct` |
| `ask_question` | Question asked on a property page | `item_id`, `answered_from_record` |
| `open_assistant_chat` | "Tirar dúvidas" on a property (phone) | `item_id` |
| `begin_visit_booking` | "Agendar visita" | `item_id` |
| `book_visit` | Buyer confirms a slot with the assistant | `item_id`, `days_ahead` |
| `whatsapp_click` | Any wa.me link | `location` (path) |
| `generate_lead` | Any capture form sent (owner, agency, developer, investor, rental admin, auction) | `lead_type` (interest kind), `page_path`, `marketing_consent` |
| `begin_signup` | "Começar com um imóvel" on /para-corretores | `location` |
| `select_plan` | Plan link on /para-corretores, or plan chosen in signup | `plan`, `location` (`for_brokers`/`signup`) |
| `signup_step` | Each signup step shown | `step` |
| `sign_up` | Signup finished, before opening Anúncios | `method` (`phone`), `plan` |
| `publish_ad` | Broker publishes an ad (Anúncios) | `item_id`, `channels`, `value` (daily budget), `currency` |
| `module_interest` | "Quero ser avisado" on an upcoming module | `module` |
| `view_bank_listings` | /leilao list shown, and on every filter change | `search_term` (city slug), `neighborhood`, `modality` (`all` or key), `results_count`, `filters` (keys only), `estimates_available`, `is_demo` |
| `view_bank_listing` | Caixa property page opened (/leilao/caixa/{id}) | `item_id` (`caixa-{number}`), `item_category`, `modality`, `neighborhood`, `has_estimate`, `price_vs_estimate` (or the no-estimate reason), `listing_status`, `is_demo`, `value` (compared price), `currency` |
| `select_bank_listing` | Caixa card clicked | `item_id`, `modality`, `location` (`list`/`neighborhood_module`) |
| `bank_outbound_click` | "Ver na CAIXA" or "Baixar edital" | `item_id`, `modality`, `target` (`caixa_page`/`edital`) |
| `bank_alert_click` | "Avise-me de imóveis parecidos" on a Caixa property (the form itself sends `generate_lead`, `lead_type: auction`) | `item_id`, `location` |
| `open_bank_listings` | "Imóveis da CAIXA" tab in search, or "Ver todos" in the neighborhood module | `location` (`search_tab`/`neighborhood_module`) |

| `property_created` | Broker creates a property (Imóveis) | `property_kind`, `transaction` |
| `listing_published` | A property goes live on a channel | `channel` |
| `ad_regenerated` | "Gerar outra versão" on the AI ad | `item_id` |
| `lead_stage_changed` | Lead moved on the Kanban (drag or menu) | `from_stage`, `to_stage` |
| `ai_handoff_taken` | Broker takes over a conversation from the AI | — |
| `ai_handed_back` | Broker hands a conversation back to the AI | — |
| `message_sent` | Broker sends a message | `from_ai_draft` |
| `appointment_confirmed` | A visit is confirmed in a free slot | `booked_by_ai` |
| `proposal_comparison_sent` | Side-by-side proposals sent to the owner | — |
| `begin_checkout` | Paid plan → Stripe Checkout (before the redirect) | `plan` |
| `plan_request` | Paid plan requested while billing is off | `plan` |
| `add_on_request` | Add-on requested while billing is off | `add_on` |
| `add_on_changed` | Add-on quantity changed on the subscription | `add_on`, `quantity` |
| `plan_downgrade` | Back to Grátis | — |

Broker OS events are sent from the data functions in `apps/web/src/lib/data/` (one place per
action), so every screen that performs the action is covered. They go to PostHog and to the
dataLayer; they are in `EVENT_PARAMS`, so the GTM container sends them to GA4 as well.

### Casvitta Viagens (docs/plans/TRAVEL_PLAN.md §8)

`content_group` comes from one mapping, `apps/web/src/lib/content-group.ts`: `travel_home`
(/viajar), `travel_destination`, `travel_results`, `travel_peak_dates`, `stay`, `trip` (request
sent), `travel_invest`, `travel_hosts`, `travel_guide`, `how_we_earn` and `app_travel` (broker app).
Other pages send none yet.

| Event | When | Params |
|---|---|---|
| `select_content` | "Viajar" in the header or mobile menu | `content_type` (`nav`), `item_id` (`viajar`), `location` (`header`/`mobile_menu`) |
| `search` (TripSearch) | Travel search submitted | `transaction` (`stay`), `search_term` (destination slug or `free_text`), `travel_tab`, `has_dates`, `days_ahead`, `nights`, `guests`, `location` (`travel_home`/`destination`/`results`) |
| `view_search_results` (travel) | Results shown | `transaction` (`stay`), `search_term`, `results_count`, `verified_count`, `partner_count`, `filters` (keys), `peak_date` |
| `view_item` (stay) | Stay page | `item_id` (stay code), `item_category`/`transaction` (`stay`), `neighborhood` (region slug), `booking_mode`, `source_kind`, `is_demo`, `value` (total for the dates, 0 without), `currency` |
| `select_item` | Stay card clicked | `item_id`, `item_list_name`, `index`, `source_kind`, `sponsored` |
| `generate_lead` | also `lead_type` `stay_request` (+ `booking_mode`, `nights`, `guests`, `value`), `host_interest`, `travel_alert` | |
| `whatsapp_click` | `location` also `stay_request`, `host_contact` (set with `data-whatsapp-location` on the wa.me link; else the path) | |
| `view_promotion` | Partner module ≥ 50 % visible, once per page view | `promotion_id`, `creative_slot`, `partner`, `product`, `placement`, `content_group` |
| `select_promotion` | Partner offer clicked | same + `position`, `price_bucket` |
| `affiliate_click` | `/ir/[click_id]`, before the redirect | `partner`, `product`, `placement`, `click_id`, `content_group` |
| `trip_reminders_opt_in` | Reminder checkbox changed | `item_id`, `opted` |
| `simulate_rental_income` | First change in the investment simulator | `search_term`, `manager`, `property_kind` |
| `begin_host_signup` | "Anunciar minha hospedagem" | `location` |
| `host_onboarding_step` | Each onboarding step | `step`, `host_kind` |
| `host_verification_submitted` | Verification sent | `host_kind`, `docs_count` |
| `host_published` | First stay live | `host_kind`, `booking_mode` |
| `connect_calendar` | iCal import saved | `platform` |
| `respond_booking_request` | Host acts on a request | `action`, `response_minutes` |

Server-side (Measurement Protocol, not in GTM): `purchase_affiliate` when a network approves a
commission. Payments are out of this milestone, so `begin_checkout`, `add_payment_info`,
`purchase`, `refund`, `report_stay_problem`, `submit_review` and `buy_featured_package` are not sent.

Server-rendered pages send their view events (`view_search_results`, `view_item`) through
`components/TrackOnMount.tsx`.

Server components track clicks declaratively: `data-track="event_name"` plus `data-track-*`
attributes (`data-track-item-id="x"` becomes param `item_id`).

## PostHog

Every `track()` call also goes to PostHog with the same name and params (`page_view` becomes
PostHog's `$pageview`, with `$current_url`). Code: `apps/web/src/lib/posthog.ts`; nothing else
calls the SDK.

- **Key:** `NEXT_PUBLIC_POSTHOG_KEY` (public `phc_…`, US Cloud project). Empty disables PostHog;
  CI, e2e and `make` e2e builds leave it empty. Production: the default in `Makefile` (`make deploy-web`).
- **Ad blockers:** the browser sends to `/ingest/*` on our own host; `next.config.ts` rewrites it to
  `us.i.posthog.com` (and `/ingest/static/*` to `us-assets.i.posthog.com`). `src/proxy.ts` skips
  `/ingest/`. Next's trailing-slash redirect is off for that reason (`skipTrailingSlashRedirect`),
  and `src/proxy.ts` does the 308 for page paths itself (`/comprar/` → `/comprar`).
- **Loading:** the SDK is imported after first paint (`AnalyticsListener`); earlier events queue.
- **Never tracked:** the backoffice host (`admin.*`), and staff "Ver como o cliente" sessions (all
  capture and replay stop as soon as `/v1/me` says `viewing_as`).
- **One visitor across hosts:** `cross_subdomain_cookie` keeps the anonymous id from
  `casvitta.com.br` to `app.casvitta.com.br`, so the signup → first ad funnel connects. Brokers'
  own custom domains are a separate visitor.
- **People and accounts:** `person_profiles: 'identified_only'`. On the Broker OS
  (`PostHogIdentify` in the app layout) the user is identified by `user.id` with `creci_status` and
  `is_demo`, and grouped as `workspace` (`workspace.id`, `plan`, `is_demo`). Never names, emails or
  phones. Sign-out calls `posthog.reset()`.
- **Broker OS privacy:** pages show lead names, phones and WhatsApp messages, so on `app.*`
  autocapture keeps no element text or attributes, session replay masks every text node
  (`maskTextSelector: '*'`), and `title`/`$el_text` are dropped from every event. All hosts mask
  form inputs in replay. Every event carries `site`.
- **Project settings (PostHog UI, once):** billing limit US$ 0 on every product; authorized
  domains `https://casvitta.com.br`, `https://*.casvitta.com.br`; session replay on; web
  analytics on. Suggested insights: acquisition funnel (`$pageview` on marketplace →
  `begin_signup` → `signup_step` → `sign_up` → `publish_ad`), activation per workspace
  (`property_created` → `publish_ad` → `appointment_confirmed`), weekly active workspaces,
  buyer funnel (`view_item` → `begin_visit_booking` → `book_visit`), `generate_lead` by
  `lead_type`, and `begin_checkout`/`plan_request` by `plan`.
- **LGPD:** PostHog (US) is a processor with international transfer; the privacy policy must say
  so before the key goes to production.

## GTM container setup (one time, in tagmanager.google.com)

Shortcut: `infra/gtm/casvitta-app-events.json` (GA4 `G-XW8GHEDHEL`) has everything in steps 1–3:
the "Google tag - GA4" base tag (`send_page_view=false`, Initialization - All Pages), all Data
Layer Variables, the "App events" trigger and the "GA4 - App events" tag. Import it with
Admin → Import Container → Existing workspace → **Merge** → "Overwrite conflicting tags,
triggers and variables". Never choose Overwrite: it deletes everything not in the file.
Regenerate it whenever events or params change: every dataLayer event and its params are listed in
`apps/web/src/lib/analytics-events.ts` (a compile-time check keeps it equal to the `TrackEvent`
types), and

    node infra/gtm/generate.ts && pnpm exec prettier --write infra/gtm/casvitta-app-events.json

rebuilds the trigger regex, the Data Layer Variables and the tag's parameter mappings, keeping the
ids of existing variables (a Merge import then only adds or updates).

1. **Google tag** with your GA4 measurement ID (`G-…`). Turn off "Send a page view event when
   this configuration loads" (the app sends `page_view` itself, including on client-side route
   changes). Trigger: Initialization – All Pages.
2. **Data Layer Variables** for each param above (`item_id`, `value`, `currency`, `plan`, …).
3. **One GA4 Event tag**: event name `{{Event}}`, event parameters mapped from those variables.
   Trigger: Custom Event, event name matching the regex
   `^(page_view|search|view_search_results|save_search|view_item|simulate_financing|ask_question|open_assistant_chat|begin_visit_booking|book_visit|whatsapp_click|generate_lead|begin_signup|select_plan|signup_step|sign_up|publish_ad|module_interest|view_bank_listings|view_bank_listing|select_bank_listing|bank_outbound_click|bank_alert_click|open_bank_listings|select_content|select_item|view_promotion|select_promotion|affiliate_click|trip_reminders_opt_in|simulate_rental_income|begin_host_signup|host_onboarding_step|host_verification_submitted|host_published|connect_calendar|respond_booking_request)$`.
4. In GA4, mark as key events: `generate_lead`, `sign_up`, `book_visit`, `publish_ad`,
   `bank_outbound_click` (optionally `whatsapp_click`), and for Casvitta Viagens
   `affiliate_click`, `purchase_affiliate` and `host_published`. Register the params as custom
   dimensions/metrics (`lead_type`, `plan`, `site`, `invest_mode`, `results_count`, …). Travel:
   dimensions `content_group`, `travel_tab`, `booking_mode`, `source_kind`, `placement`, `partner`,
   `product`, `host_kind`, `peak_date`; metrics `nights`, `guests`, `results_count`,
   `verified_count`. Explorations: "Search → stay → request" by destination, "Partner module →
   click → commission" by placement, "Host signup → verification → published".
5. Publish the container. Check with GTM Preview on `http://localhost:3000` (dev uses the real
   container) or GA4 DebugView.
