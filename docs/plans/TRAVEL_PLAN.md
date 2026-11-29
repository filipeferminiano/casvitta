# Plan — Milestone TR: Casvitta Viagens

Status: **awaiting the owner's "go"**. Findings behind this plan: `docs/research/travel-sources.md`. Spec: `docs/prompts/PROMPT_TRAVEL_BUILD.md`.

Mockups covered: `docs/mockups/travel/00`–`11` (all boards except `12-english-phase-3`), `docs/mockups/backoffice/24`–`30` + `27b` + `24-30-affiliate-states`. No mockup: host verification queue (→ DEVIATIONS.md).

## 0. Decisions needed before TR-A

1. **Branch base (decided 28/11/2026).** `feat/travel` starts from `release/caixa` (what runs in production) in its own worktree, so the uncommitted scrape work on `research/caixa-data` stays untouched. Travel migrations are numbered from `0040`. `feat/supply` (crawler and supply work, migrations `0032`–`0035`) was merged into `feat/travel` on 29/11/2026, and `0040` now descends from `0035`.
2. **No payments in this milestone (owner, 28/11/2026).** Revenue is affiliate commissions only. Protected booking (TR-F checkout, Minha viagem, payouts, problems, reviews, server-side `purchase`/`refund`) and host featured packages (AF6) are **deferred**. No escrow port, no payment partner. The payment-partner research stays in `docs/research/travel-sources.md` for later.
3. **Thresholds** (config, §5 below) — accept or change.

## 1. Domains and packaging

- `app/domains/travel/` — destinations, regions, events, peak dates, hosts + documents, stays, rate periods, calendar/iCal, booking requests, aggregates, trip reminders. `stays.booking_mode` keeps both values in the enum, but only `whatsapp_request` is used.
- `app/domains/affiliates/` — **separate domain**: platform-level, staff-operated, own jobs and roles; travel pages only read its cached placement config. Products will later extend beyond travel (e.g. insurance on property pages).
- New ports (fake adapter each; real adapter behind a flag):
  - `integrations/affiliate_networks` — one adapter per network (Awin, CJ, Impact, Travelpayouts) + `csv` parser with a per-partner column map.
  - `integrations/partner_prices` — price/availability per partner (Expedia Rapid, Viator); fake returns fixture offers.
  - `integrations/ical` — fetch + parse/emit (icalendar lib).
  - `integrations/ga4_mp` — Measurement Protocol (only `purchase_affiliate` for now); no-op when `GA4_API_SECRET` is empty.
  - `integrations/osm` — Overpass lookup at publish time, cached.
- `integrations/whatsapp` stays as is (only the fake exists; no real adapter/inbound webhook yet — templates are sent through `send_template`; "SAIR" handling hooks into the inbound handler when the real adapter lands, tested through the fake).

## 2. Migrations (Alembic, one per phase, from `0040`)

| Rev | Phase | Tables |
|---|---|---|
| 0040 | TR-A | `destinations`, `destination_regions`, `destination_events`, `peak_dates` (platform-level) |
| 0041 | TR-B/C | `hosts` (workspace_id, kind), `host_documents` (kind, status, file ref private, checked_by/at, result JSON), `stays` (workspace_id, code `CV-…`, host_id, property_id NULL, destination/region, capacity…, `tourism_tax_cents` NULL, `booking_mode`, `condo_statement` + `condo_statement_at`, status, `is_demo`), `stay_rate_periods`, `calendar_blocks`, `ical_feeds`, `booking_requests` (+ `lead_id`, `conversation_id`, `hold_until`) |
| 0042 | TR-D1 | `partners`, `partner_checklist_items`, `placements`, `placement_partners`, `ab_tests`, `ab_variants`, `partner_offer_cache`, `affiliate_clicks`, `staff_approvals` (generic two-person approval), `affiliate_switches` (global kill switch state) |
| 0043 | TR-D3 | `affiliate_import_runs`, `affiliate_conversions`, `affiliate_manual_matches`, `affiliate_payouts`, `affiliate_month_close` |
| 0044 | TR-D4 | `affiliate_link_checks`, `affiliate_price_api_metrics`, `affiliate_rule_audits`, `affiliate_page_hides`, `trip_reminders`, `trip_reminder_sends`, `reminder_templates` |
| 0045 | TR-E | `destination_month_stats`, `destination_region_stats`, `destination_investment_estimates` |

Tenant tables (`hosts`, `stays`, children, `booking_requests`, `bookings`…) carry `workspace_id` and go through the repository layer with tenant tests. `affiliate_*`, `partners`, `placements`, destinations and aggregates are platform-level (like `bank_listings`). No IP, no personal data in `affiliate_clicks`; GA `client_id` is stored only to send the server-side event.

## 3. Final routes

**Public (marketplace host)**

| Route | Board | content_group |
|---|---|---|
| `/viajar` | 02 / VG2 | `travel_home` |
| `/viajar/[uf]/[cidade]` | 03 / VG3, AF2, TP1 | `travel_destination` |
| `/viajar/[uf]/[cidade]/hospedagens` | 04 / VG4, AF1 | `travel_results` |
| `/viajar/[uf]/[cidade]/[data-forte]` (`reveillon`, `carnaval`, `semana-santa`, `ferias-de-julho`, feriado keys) | 04 / TP2 | `travel_peak_dates` |
| `/viajar/hospedagem/[codigo]` | 05 / VG5, AF3, TP3 | `stay` |
| `/viajar/pedido/[codigo]` (request sent: AF4 adapted — TripPlanner + WhatsApp reminders opt-in; no payment) | 06 / AF4 | `trip` |
| `/viajar/seguranca` | 10 / TP5 | `travel_guide` |
| `/viajar/investir`, `/viajar/investir/[uf]/[cidade]` | 07 / VG8, TI1 | `travel_invest` |
| `/viajar/anunciar`, `/viajar/anunciar/cadastro` | 08 / VG9, VG10 | `travel_hosts` |
| `/como-ganhamos-dinheiro` | 11 / AF8 | `how_we_earn` |
| `/ir/[click_id]` | 11 / AF8 interstitial | (inherits the source page's group in the event) |

`/ir/[click_id]`: the module links to `/ir/new?p=<placement>&o=<offer>&…` → server creates the click and 302s to `/ir/<click_id>`, which renders the 0.8 s interstitial (meta refresh + JS; works without JS) and fires `affiliate_click` via `trackBeforeNavigation`. Links carry `rel="sponsored nofollow"`. `/ir/*` is `noindex` and disallowed in robots.

**App host (`app.`)** — new "Viagens" nav section, shown only when the workspace has a `hosts` row: `/viagens` (VG11 dashboard), `/viagens/pedidos` (TB2), `/imoveis/[id]/temporada` (TB1) and `/imoveis/[id]/temporada/sincronizar` (TB3). Stays not tied to a property use `/viagens/hospedagens/[codigo]/…` with the same screens. content_group `app_travel`.

**Backoffice (`admin.`)** — new "Viagens" group: `/anfitrioes` (+`/anfitrioes/[id]`), `/afiliados`, `/afiliados/parceiros`, `/afiliados/posicionamentos`, `/afiliados/conciliacao`, `/afiliados/recebimentos`, `/afiliados/saude`, `/afiliados/lembretes`. The group appears when `travel` is in `BACKOFFICE_MODULES`.

## 4. How booking requests reach hosts

Reuse the listing-contact flow (`domains/contacts/public.py:submit_listing_contact`), not a new channel:

1. "Pedir reserva no WhatsApp" opens a short form (name, WhatsApp, consent — the same `PublicContactIn` + consent proof).
2. `travel.requests.submit` → re-reads iCal → creates `booking_requests` → `bind_workspace(host)` → `contacts.upsert_contact` → `leads.open_lead(source='travel_request', property_id=stay.property_id)` → `conversations.get_or_open(channel=PAGE)` → `record_inbound` with the prefilled text (code, dates, guests).
3. The host gets `travel_request_new_host` (template) and sees the request in TB2 and in Conversas. The guest gets a `wa.me` link to the host with the same prefilled text, plus `travel_request_received`.
4. Accept → 24 h hold (`calendar_blocks` source `casvitta`, `hold_until`) → contract over WhatsApp → "Registrar sinal". No AI assistant on travel conversations (the AI is a broker qualification tool; owners/inns get none, as in rule 15).

Unverified hosts: requests are blocked at the API (VG13 state), and their stays are never in search.

## 5. Thresholds (config, `apps/api/app/core/settings.py`)

| Setting | Proposal | Why |
|---|---|---|
| `TRAVEL_MEDIAN_MIN_N` | 10 stays with a rate in that month | Below this a median moves with one listing |
| `TRAVEL_INVEST_MIN_N` | 10 (hard floor 5, rule 12) | Estimates need ≥ 5 comparables by rule 12 |
| `TRAVEL_INDEX_DESTINATION_MIN_STAYS` | 5 verified published stays | Otherwise the page is thin → `noindex` but still live and useful (regions, how to get there, climate) |
| `TRAVEL_INDEX_PEAK_MIN_STAYS` | 3 verified stays free for the whole window | Same reasoning |
| Investment city page indexable | only when the estimate block is shown | — |
| Stay page indexable | published + host verified | spec |
| Results / filters / dates | always `noindex`, canonical → destination | spec |
| Request hold | 24 h | spec |

## 6. Backoffice roles (`domains/staff/permissions.py`)

Current roles: `admin`, `operations`, `commercial`, `finance`, `read_only`. Mapping:

| Spec role | Implementation |
|---|---|
| `afiliados` | **new** `StaffRole.AFFILIATES` |
| `financeiro` | existing `finance` + new permissions |
| `admin` | existing `admin` (gets everything) |
| `leitura` | existing `read_only` (`affiliates.view`, `travel.hosts.view`) |

New permissions: `affiliates.view`, `affiliates.manage` (partners, placements, A/B, CSV, manual match), `affiliates.finance` (payouts, FX, invoices, close, export), `affiliates.approve` (second approval) and `affiliates.kill_switch` (admin only, SENSITIVE → re-auth), `travel.hosts.verify` (operations + admin).

Two-person approval: generic `staff_approvals` (action, payload, requested_by, approved_by ≠ requested_by, status). Used for: new placement, placement ON, partner reactivation, and the kill-switch restore (two distinct admins). OFF / pause / kill are immediate. Everything is audited with `staff.audit.record`.

## 7. Jobs (arq cron, `workers/settings.py`)

- every 15 min: `ical_sync`
- 06h: `affiliate_link_checks`, `affiliate_price_metrics`, `affiliate_rule_audit` (crawl a sample of our own pages and check search logs; a failing rule writes `affiliate_page_hides` → modules hidden + high alert)
- 07h: `affiliate_import` (per network; failed run → nothing published, previous data kept), then `purchase_affiliate` via GA4 MP for newly approved conversions
- Monday: `affiliate_weekly_review` (RPM/EPC per placement/variant, "Sugestão da revisão semanal"; never switches anything off)
- hourly: `trip_reminders_dispatch` (9h–20h in the destination's TZ, max 4, auto-pause a stage when SAIR > 3 %)
- nightly: `travel_aggregates`

## 8. GA4 events as implemented

- `content_group` mapping built once in `apps/web/src/lib/content-group.ts` (route → group; it doesn't exist yet, PD's mapping was never built), sent on `page_view`.
- Changed events: `search`, `view_search_results`, `view_item`, `generate_lead`, `whatsapp_click`, and `select_content` (nav) — as listed in spec §6b.
- New events: `select_item`, `view_promotion` (IntersectionObserver ≥ 50 %, once per module per page view; also counted server-side for RPM via a beacon to `POST /v1/public/affiliates/views`), `select_promotion`, `affiliate_click`, `trip_reminders_opt_in`, `simulate_rental_income`, `begin_host_signup`, `host_onboarding_step`, `host_verification_submitted`, `host_published`, `connect_calendar`, `respond_booking_request`. Deferred with payments: `begin_checkout`, `add_payment_info`, `purchase`, `refund`, `report_stay_problem`, `submit_review`, `buy_featured_package`.
- Server-side event (MP): `purchase_affiliate`.
- Exact dates become `days_ahead` / `nights`; there is a test that rejects emails, phones, CPF/CNPJ, Cadastur and date strings in any param.
- GTM file: there is no generator today (the JSON is hand-edited). I'll add `infra/gtm/generate.ts`, which builds the trigger regex, the DLVs and the param mappings (including `ecommerce.items`) from one event/param registry next to `analytics.ts`. A test fails if the registry and the `TrackEvent` union drift apart.

## 9. Conflicts and risks found

1. **Lei 11.771 art. 22 §6 (Lei 14.978/2024).** Platforms may share liability for offering unregistered *meios de hospedagem*, and art. 23 now covers "tácito" contracts. This could reach residential stays. Lawyer review needed before `TRAVEL_PUBLIC`.
2. **Condo rule.** VG8/TI1 state it as settled. STJ Tema 1.443 is pending (nationwide suspension since 09/2026), so the copy must say so.
3. **IBS/CBS.** The boards cite the wrong article for "temporada = hotelaria": it is art. 253, not 251. The R$ 240 mil threshold is IPCA-indexed.
4. **Guest registration.** The FNRH copy ("exigido por lei") only holds for lodging businesses in Cadastur. Residential stays need different wording.
5. **Booking.com terms** likely forbid price comparison and aggregates. The hotel price-compare row may run on Expedia only, or without prices, at launch.
6. **Badge naming.** DESIGN_SYSTEM says "Destaque pago" for sponsored listings. Travel uses "Patrocinado", which matches CLAUDE.md's Destaques rule. I'll use "Patrocinado" and record it in DEVIATIONS.md.
7. **CRECI.** CRECI shows only on stays whose host kind is `broker` (rule 1 covers broker-intermediated listings). Owners and inns get no CRECI.
8. **Owner hosts and rule 15.** Rule 15 keeps owner listings off the marketplace until there's a data model without a workspace. Travel hosts each get a workspace (a normal account) and a separate `hosts` row, so rule 15's "no workspace" model isn't needed. Owner temporada stays still go live only behind `TRAVEL_PUBLIC`. Please confirm this reading.
9. **No real WhatsApp adapter yet.** Requests, templates and SAIR are built on the fake. Real delivery depends on the WhatsApp Cloud adapter, which is outside this milestone.
10. **No reviews without protected booking.** The spec allows reviews only from paid protected stays, so stay pages show no rating and no `AggregateRating` until payments exist. Hosts see "Reserva protegida · em breve" on VG9/VG10; the VG11 dashboard drops the protected-share, payout and review blocks.
11. **Size.** This is 8 phases and roughly 50 tables, ~40 screens and 7 jobs. I'll build phase by phase, run `make check` per phase and commit once per phase, and stop after each phase for your review only if you ask.

## 10. Flags

- `TRAVEL_PUBLIC` (API) + web live area `travel` (`NEXT_PUBLIC_LIVE`, build time) — launch flags, switched on together. Without the live area "Viajar" is not in the nav; without `TRAVEL_PUBLIC` the API answers 404 and `/viajar*` is a 404 page (no capture page: there is no board for one). `TRAVEL_INCLUDE_DEMO` shows the demo content (dev/e2e only; refused in production).
- Reference data (destinations, peak dates): `python -m app.domains.travel.reference`, idempotent, on every deploy.
- Local development reads the API (no demo JSON): run it with `TRAVEL_PUBLIC=true TRAVEL_INCLUDE_DEMO=true` after `uv run python -m app.scripts.seed_travel_demo`. Production builds without the `travel` live area stay OFF.
- `AFFILIATES_ENABLED` — master switch, separate from the admin kill switch, which is DB state.
- `GA4_API_SECRET`, `GA4_MEASUREMENT_ID`.
- Network tokens: `AWIN_API_TOKEN`, `CJ_API_TOKEN`, `IMPACT_*`, `TRAVELPAYOUTS_TOKEN`.
- Price-API keys: `EXPEDIA_RAPID_*`, `VIATOR_API_KEY`.
- All of them are listed in `.env.example`; fake adapters are used when they're missing.

## 11. Order (one commit per phase, branch `feat/travel`, no push)

TR-A, TR-B, TR-C, TR-D1, TR-D2, TR-D3, TR-D4, TR-E. TR-F is reduced to the host dashboard (VG11 without payment blocks), folded into TR-C.
