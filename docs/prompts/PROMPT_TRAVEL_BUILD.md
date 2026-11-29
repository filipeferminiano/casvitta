# Prompt for Claude Code — Milestone TR: Casvitta Viagens (travel unit, vacation rentals, partner affiliates) + Google Analytics

Paste the block below into Claude Code at the repo root.

It builds on:

- the marketplace and navigation (`docs/mockups/navigation`, `apps/web/src/lib/site-nav.ts`);
- the CRM (`docs/prompts/PROMPT_CRM_BUILD.md`);
- the backoffice (`docs/prompts/PROMPT_BACKOFFICE_BUILD.md`);
- the public-data milestone (`docs/prompts/PROMPT_PUBLIC_DATA_BUILD.md`). If PD is not merged yet, the plan explains how `content_group` is added.

---

```
Milestone TR: build Casvitta Viagens, the travel unit designed in docs/mockups/travel/, with Google Analytics (GTM → GA4) tracking specified below.

The unit is separate from buying and renting:
- The main home keeps only Comprar and Alugar.
- "Viajar" is a new top-menu item that opens its own home with the travel search and travel options.

Read these first; they are binding:
- CLAUDE.md
- docs/DESIGN_SYSTEM.md
- docs/analytics.md
- docs/mockups/README.md
- docs/mockups/travel/README.md (read its notes on the older "Temporada" boards)

## Why
Vacation rentals in Brazil run on trust problems, the biggest being fake listings that ask for a Pix deposit. Casvitta already verifies people (CRECI, CNPJ). The travel unit uses that to:
- bring a new consumer audience. Guests are the customer here, not brokers;
- earn from four sources:
  - partner commissions (hotels, cars, tours, insurance, flights);
  - featured packages for hosts;
  - later, a protection fee on protected bookings;
- produce real nightly-rate and occupancy data. That data feeds "quanto rende temporada" investment pages, which send buyers to brokers.

## Scope
In:
- "Viajar" in the header and mobile menu.
- Public pages:
  - /viajar home;
  - destinations;
  - results;
  - peak-date pages;
  - stay page;
  - trust guide;
  - investment pages;
  - hosts landing;
  - "Como ganhamos dinheiro".
- Hosts:
  - onboarding and verification;
  - calendar, prices and iCal sync;
  - booking requests;
  - host dashboard;
  - featured packages.
- Partner/affiliate layer:
  - outbound redirect with click ids;
  - price compare;
  - add-ons;
  - trip planner;
  - WhatsApp trip reminders (opt-in);
  - commission reconciliation.
- Protected booking, built end to end behind a flag that stays OFF.
- A minimal staff queue for host verification.
- The affiliate operation in the backoffice (BO24–BO30, `docs/mockups/backoffice/24-…` to `30-…`, and `docs/mockups/travel/00-overview/affiliate-operations`):
  - overview;
  - partners;
  - placements and A/B tests;
  - reconciliation;
  - payouts and month close;
  - health and rules;
  - trip reminders.
- GA4 tracking, SEO (sitemaps, JSON-LD, indexing rules) and tests.

Out:
- English/Spanish (board 12 is a phase-3 reference only).
- Destinations outside Brazil.
- Our own flight, car or insurance inventory (partners only).
- Instant booking in WhatsApp-request mode.
- Any change to the main home's search box. It already matches VG1: Comprar/Alugar only.

## 0. Verify before coding (put findings in docs/research/travel-sources.md)
1. **Partner programs.** For each one, record:
   - the network;
   - the commission model;
   - the cookie window;
   - whether a price/availability API exists for affiliates and how access is approved;
   - the deeplink format and the subid parameter;
   - whether the terms allow storing or showing partner prices and computing aggregates from them;
   - attribution and disclosure rules.

   The numbers below come from my research and may be out of date:
   - hotels: Booking.com via CJ (≈4%), Expedia/Hoteis.com;
   - cars: DiscoverCars (≈€19 per booking, 365-day cookie) and Rentcars via Awin (1–4.5%);
   - insurance: Assist Card (≈40%);
   - tours: a tours marketplace with an affiliate program;
   - flights: a flight-comparison affiliate.

   Where there is no price API, the UI uses the "no price" states (AF8): a link to the partner without a price. Never scrape partner sites.
2. **Host verification sources:**
   - CNPJ: reuse the existing Receita job from prospecting.
   - Cadastur: find the official public lookup or open dataset, its fields and how often it is refreshed.
   - CRECI: reuse the existing CRECI check (backoffice `creci`).
   - Ownership for individual owners: document upload plus manual staff review.
3. **Legal statements in the copy.** List each one with its source. Keep them in one content file with `source` and `verified_at`; I confirm them before launch. Pages that show an unconfirmed statement stay behind the launch flag:
   - Lei do Inquilinato: a vacation rental of up to 90 days, with rent payable in advance;
   - Lei Geral do Turismo: Cadastur required for pousadas and hotels;
   - the guest-registration requirement ("Registro de hóspedes … exigido por lei"). Which rule applies to residential rentals, and which to lodging businesses?
   - the condominium rule for short-term rental (VG8/TI1 cite STJ and "2/3"). Verify both the court and the quorum;
   - the IBS/CBS rule for people with more than 3 properties and over R$ 240 mil revenue (LC 214/2025).
4. **Protected booking.** Casvitta never holds guest money.
   - List payment partners that offer split payments with custody, so the host is paid out after check-in, plus Pix and card refunds. Include each one's onboarding requirements for hosts (KYC) and its fees.
   - Recommend one; I decide.
   - Build against a `payments` port with the existing fake adapter. Look at `apps/api/app/integrations/payments` first.
5. **WhatsApp.** Business-initiated reminders need approved message templates. List the templates (D-30, D-7, D-2, D+1, booking request, booking confirmed) for me to submit.
6. **Other data sources:**
   - climate: INMET climatological normals (AF2);
   - nearby places: OpenStreetMap (ODbL attribution, as on the stay page).

   Record URLs and licenses.

## 1. Data model (apps/api, new domain `travel`)
Migrations with Alembic. `city`/`uf` are dimensions everywhere.

- **Destinations.**
  - `destinations`: uf, city slug, name, kind (praia/serra/campo/cidade), coordinates, how to get there (airports and distances, bus).
  - `destination_regions`: slug, name, one-line profile.
  - `destination_events`: name, months, price effect alto/médio.
  - `peak_dates`: key, name, year, date range. Seed 2026/27 and 2027 as on VG2: Réveillon, Carnaval, Semana Santa, Férias de julho and the feriados.
- **Hosts.** `hosts` (one per account or company):
  - kind: owner / inn_hotel / manager / broker;
  - verification status per document: pending / in_review / valid / invalid / not_informed;
  - CNPJ, Cadastur number and its expiry, and a link to the CRECI record.

  Documents are private files. Guests only ever see the badges.
- **Stays.**
  - `stays`:
    - code (`CV-…`, opaque);
    - host;
    - optional `property_id`, so a broker's existing property can get a Temporada mode (TB1 lives under Imóveis › CV-… › Temporada);
    - destination and region;
    - capacity, bedrooms, bathrooms, parking;
    - amenities, rules, check-in/out times, pets, parties;
    - cleaning fee, deposit;
    - `tourism_tax` (nullable means "Não informado");
    - cancellation policy;
    - `booking_mode`: `whatsapp_request` | `protected`;
    - the host's condo statement for short-term rental (declared, with its date, as on TP3).
  - `stay_rate_periods`: name, date range or weekday rule, nightly or package price, minimum nights.
- **Calendar.**
  - `calendar_blocks`: source casvitta / ical:<platform> / owner, date range.
  - `ical_feeds`: import URL, export token, last read, status, error.
  - Read every 15 min, and again right before a request is accepted or a payment is created. Conflicts mark the request as a conflict and nothing is confirmed (TB3).
- **WhatsApp-request mode.**
  - `booking_requests`: stay, dates, guest counts, total, deposit, origin, status new / contract_sent / deposit_registered / declined / conflict / expired, response time.
  - Requests reach the host through Casvitta's WhatsApp and conversations, as today's listing contacts do. In the plan, say which existing flow you reuse.
  - Accepting holds the dates for 24 h (TB2).
- **Protected mode (flagged).**
  - `bookings`: status pending_payment / paid / checked_in / payout_held / paid_out / cancelled / refunded; amounts; protection fee; host fee; payment-partner ids.
  - `guest_documents` (private).
  - `payouts`.
  - `problem_reports`: within 24 h of check-in; they hold the payout.
  - `reviews`: only from completed protected bookings; one per booking.
  - Fees are config values: guest 6% "em teste", host 3% "em teste".
  - A Pix code lasts 30 min and holds the dates until then.
- **Aggregates.**
  - `destination_month_stats`: nightly median for 2 guests by month, the N behind it, and the period.
  - Region medians.
  - Investment estimates per destination (VG8, TI1):
    - nightly median, estimated occupancy, typical purchase price, estimated result before taxes, N listings;
    - the method is documented.
  - Compute them only from Casvitta listings, unless §0 shows that the partner terms allow using partner prices.
  - Show a number only when N ≥ a threshold (propose one). Otherwise hide that block, keep the page useful, and follow the indexing rules in §2.
- **Partners and affiliate operation** (domain `affiliates`, or a sub-package of `travel`; say which in the plan).
  - `partners`:
    - name, product, network (CJ / Awin / direct);
    - commission model and value, cookie window;
    - payout currency, payment minimum;
    - deeplink template and subid param;
    - disclosure text;
    - `price_display_allowed` (from the terms), price-API capability;
    - terms file, owner;
    - status: in_approval / active / in_review / paused.
    - Activation checklist items, as on BO25. A partner is selectable in placements only when the checklist is complete.
  - `placements`:
    - key, name, pages, products;
    - partners (one, or two when an A/B test is running);
    - enabled;
    - display conditions (e.g. dates present, airport ≤ 150 km), max per page;
    - no-price behavior;
    - kill rule: RPM threshold, window and minimum views. Default R$ 1 over 90 days with ≥ 5k views.
    - Turning a placement ON needs an approval by a second person (Administrador). Turning it OFF is immediate.
  - `ab_tests`: placement, variants (partner per variant), split, assignment per visitor (stable, cookie-based, no personal data), start, planned days, minimum days before a decision, result and decision.
  - `partner_offer_cache`: offer, price, `checked_at`.
  - `affiliate_clicks`: opaque `click_id`, partner, product, placement, AB variant, content_group, page path, created_at, `is_test` (from the link tester). No personal data and no IP stored.
  - `affiliate_import_runs`: source, method (API / CSV upload), started/finished, rows, new, status, error.
  - `affiliate_conversions`:
    - partner order id, `click_id` (nullable), sale date, sale value, commission, currency;
    - status: pending / approved / reversed / paid;
    - match status: matched / unmatched with a reason (empty subid / unknown click_id / outside cookie window / unknown partner) / manually matched (who, when, evidence note).
    - Never store customer personal data that a network may send.
  - `affiliate_payouts`: network, month, approved (BRL and original currency), FX rate used (from the bank credit date), received, difference with an explanation, below-minimum carry-over, invoice (NF) number, status.
  - `affiliate_month_close`: month, checklist items, closed_by, closed_at.
  - `affiliate_link_checks`: daily deeplink test results per partner.
  - `affiliate_price_api_metrics`: calls, error rate, p95, share of cache older than 6 h.
  - `affiliate_rule_audits`: daily crawl results per rule, with offending URLs.
- Every change to partners, placements, tests, matches and payouts goes to the existing audit log.
- **Trip reminders.**
  - `trip_reminders`: opt-in flag and timestamp, schedule; at most 4 per trip; "SAIR" stops them.
- **Featured packages (AF6).**
  - Bought through the existing billing domain.
  - Limited slots per destination and date window; show "3 de 6 vagas".
  - Shown only in searches whose dates fall inside the package and for which the room has availability. Always labeled "Patrocinado".
- **Demo seed.**
  - Destinations: Gramado, Ubatuba, Florianópolis, Porto de Galinhas.
  - Stays from all host kinds, partner offers and requests, all with `is_demo`.

## 2. Public pages (apps/web, server-rendered main content)
Routes are proposals; confirm them in the plan.

- Header and mobile menu: add "Viajar" with the "Novo" badge between Vender and Ferramentas, through `site-nav.ts` (one model for header, mobile menu, home link blocks and /mapa-do-site). The main home (`/`) does not change otherwise.
- `/viajar` (02, VG2):
  - dark hero with TripSearch;
  - tabs Hospedagem (ours) and Voos / Carros / Passeios / Seguro viagem (partner search pages or outbound, each labeled as a partner);
  - shortcuts;
  - sections: destinos em alta, "Tudo para a viagem", trip types, peak dates, trust, regions, host CTA.
- `/viajar/[uf]/[cidade]` (03, VG3 + AF2; TP1 for beach destinations):
  - "Onde ficar em …" with key figures;
  - regions;
  - price by month (chart with a table alternative), events, tours, how to get there, related links;
  - with dates in the query, the trip planner block from AF2.
- `/viajar/[uf]/[cidade]/hospedagens` (04, VG4/AF1):
  - mixed results with SourceBadge;
  - filters: total price, protected, house/chalet, fireplace, pet, breakfast, advertiser kind;
  - the relevance explanation line.
  - Ranking: free dates, total price, reviews.
  - "Patrocinado" is always marked.
  - Partner cards and the price-compare row never appear above the first 3 verified results. With zero verified results, the partners-only state applies (AF8/VG13).
- `/viajar/[uf]/[cidade]/[data-forte]` (TP2): listings free for the whole peak window, package prices, "Últimas datas" and "Livre a partir de" states.
- `/viajar/hospedagem/[codigo]` (05). One page with two modes from `booking_mode`:
  - `protected` (VG5/AF3): StayPriceBox with the total before paying, verified host, reviews from paid stays only, nearby places (OSM), add-ons;
  - `whatsapp_request` (TP3): prices by period, deposit, the condo statement, the "antes de pagar qualquer sinal" box, "Pedir reserva no WhatsApp" with code, dates and guests prefilled.
  - A missing fee shows "Não informado". Prices always show their period.
- `/viajar/seguranca` (10, TP5).
- `/viajar/investir` and `/viajar/investir/[uf]/[cidade]` (07, VG8/TI1):
  - "Estimativa · não é recomendação";
  - N listings and the period shown;
  - the table opens in alphabetical order by state and is sortable. No ranking that judges places.
  - Links to listings for sale and to the financing tools.
- `/viajar/anunciar` (08, VG9): who can list; the comparison of the two ways to get paid.
- `/como-ganhamos-dinheiro`: all monetization in plain words (AF8 text), linked from every AffiliateDisclosure and from the footer.
- SEO:
  - Index /viajar, destination pages and peak-date pages only when they pass a content threshold (propose one). Stay pages are indexable when published and verified.
  - Results with filters or arbitrary dates are noindex, with a canonical to the destination.
  - Sitemaps per section.
  - JSON-LD: VacationRental/LodgingBusiness for stays; `AggregateRating` only from real reviews.
  - Breadcrumbs as on the boards.
- New components in packages/ui, with their states from boards 11:
  - SourceBadge (5 kinds), ProtectedBadge, TripSearch (empty / filled / date error), StayPriceBox (WhatsApp / protected / partner);
  - PriceCompareRow (up to 3 offers, the lowest highlighted, `checkedAt`; one offer; failed), AddonCard, TripPlanner (0–5 ready), AffiliateDisclosure.
- Strings go in the messages files (pt-BR only now), so phase 3 can add en/es without refactoring.

## 3. Partner and affiliate layer
- Every outbound partner link goes to `/ir/[click_id]`:
  - The server creates the click (§1) and redirects with 302 to the partner deeplink, with `click_id` as the subid.
  - The page shows the 0.8 s interstitial from AF8: "A reserva, o pagamento e o atendimento são do parceiro".
  - Links use `rel="sponsored nofollow"`.
- Placements, as in AF0:
  - results price-compare;
  - car with the search dates prefilled (results and destination);
  - tours with availability on the dates;
  - the trip planner after booking or request;
  - add-ons on the stay page;
  - "Para a sua viagem" on Minha viagem;
  - partner tabs on /viajar.
- Partner rules:
  - Dates and guests are prefilled.
  - Nothing is pre-selected.
  - No false urgency.
  - Every partner price shows the time it was checked.
  - Every module carries AffiliateDisclosure.
- Placements are driven by the `placements` and `ab_tests` tables, not by code constants. The site reads them through a cached config. The fixed rules below are enforced in code and cannot be configured.
- Reconciliation job, daily at 07h:
  - Import commission reports or postbacks per network (API), and accept CSV uploads for programs without an API.
  - Match by `click_id`.
  - Update statuses: pending → approved → paid, or reversed.
  - Send `purchase_affiliate` to GA4 (§6) when a conversion is approved.
  - A failed import publishes nothing and keeps the previous data.
- Weekly job (Monday): compute RPM/EPC per placement and per variant. Create the "Sugestão da revisão semanal" for placements that are falling or under the kill rule. It is a suggestion only; nothing is switched off automatically for low RPM.
- A/B decision helper: variant RPM with a confidence statement. "Encerrar" is enabled only after the minimum days.
- Daily health jobs (06h):
  - test N deeplinks per partner with real future dates: HTTP status, subid present, dates kept;
  - record price-API metrics;
  - crawl a sample of pages for the fixed rules:
    - disclosure present;
    - partner never above the 3rd verified result (also checked from search logs);
    - price with check time;
    - nothing pre-selected;
    - `rel="sponsored"`.
  - A broken rule on a page **hides that page's partner modules automatically** until fixed, and raises a high alert.
- Global kill switch (Administrador only): turns off every partner module at once. Turning it back on needs two Administradores.
- WhatsApp trip reminders (AF4):
  - only after an explicit opt-in on the confirmation page;
  - D-30, D-7, D-2, D+1, at most 4;
  - "SAIR" stops them;
  - approved templates only.

## 4. Protected booking (flag `TRAVEL_PROTECTED_BOOKING`, default OFF in every environment)
- Checkout (VG6):
  - the responsible guest's name and WhatsApp;
  - Pix or card generated by the payment partner in its own name, with the "Nunca pague por Pix direto ao anfitrião" warning;
  - acceptance of the cancellation policy and the rules.
- Confirmation (AF4): code `VG-…` and the TripPlanner.
- Minha viagem (`/minhas-viagens/[codigo]`, VG7):
  - timeline: paid, guest documents (x of y), arrival instructions released 48 h before, check-in, payout 24 h after check-in;
  - message the host;
  - report a problem.
- States from VG13: dates taken at payment time (re-read iCal), Pix pending, cancelled with refund, problem on arrival (payout held, host has 6 h to respond).
- When the flag is OFF:
  - every stay is shown in `whatsapp_request` mode;
  - the stay page never shows the protection fee;
  - hosts see "Reserva protegida" as "em breve" on VG9/VG10.

## 5. Hosts (app host) and backoffice
- Onboarding `/viajar/anunciar/cadastro` (VG10), in 6 steps:
  1. Who you are.
  2. Verification.
  3. Stay.
  4. Calendar.
  5. Prices.
  6. Payout.

  Rules:
  - The "O que o hóspede vê" preview is shown.
  - Pousadas and hotels cannot publish without a valid Cadastur.
  - Unverified listings do not appear in search, and their WhatsApp requests are blocked (VG13).
- App, for accounts with a host profile only, in a new "Viagens" section of the existing app navigation:
  - TB1 calendar and prices by period;
  - TB2 booking requests (accept → contract over WhatsApp, register the deposit);
  - TB3 iCal sync (export URL per stay, import URLs, conflicts);
  - VG11 dashboard (occupancy, average nightly rate, unanswered requests, share of protected bookings, payouts, reviews; the payout and review blocks only when the flag is ON);
  - AF6 featured packages (purchase through billing, with the "O que esperar" numbers from real search counts, and "não prometemos reservas").
- Backoffice, host verification queue. No mockup exists: follow the existing /bo table, detail and audit patterns and record it in docs/mockups/DEVIATIONS.md.
  - Location: under the existing `moderacao`, or as `/bo/anfitrioes` (nav item "Anfitriões" in the new "Viagens" section).
  - Contents: documents, CNPJ/Cadastur/CRECI results, approve/reject with a reason, audit log.

## 5b. Backoffice: affiliate operation (BO24–BO30)
Mockups:
- `docs/mockups/backoffice/24-affiliates-overview` … `30-trip-reminders` and `24-30-affiliate-states`;
- the operating model in `docs/mockups/travel/00-overview/affiliate-operations`. Read it first; it defines the rhythm, roles, KPIs and fixed rules.

Navigation: a new "Viagens" section in the backoffice nav with Anfitriões, Afiliados · visão geral, Parceiros, Posicionamentos, Conciliação, Recebimentos, Saúde e regras, Lembretes de viagem. Badges show open alerts.

**Roles.** Add staff roles, or permissions on existing roles; follow the backoffice role model:

| Role | Can | Cannot |
|---|---|---|
| `afiliados` | Partners and placements, A/B tests, CSV upload, manual match | Fixed rules, payouts |
| `financeiro` | Payouts, FX, invoices, month close, export | Partners and placements |
| `admin` | Everything, including approvals and the kill switch | — |
| `leitura` | Read everything | Any action |

**Screens:**
- **`/bo/afiliados` (BO24, overview).**
  - KPIs:
    - estimated, approved and received commission (never summed together);
    - RPM of /viajar;
    - EPC;
    - match rate.
  - Table by placement: views, clicks, conversions, estimated commission, RPM, 7-week trend, status.
  - Estimated commission by partner.
  - Commission state bar for conversions of the period.
  - Alerts with deep links.
  - Filters: period, product, partner, destination.
  - CSV export.
  - Empty state (no partners).
  - Definitions:
    - RPM = estimated commission ÷ thousand module views;
    - EPC = estimated commission ÷ clicks;
    - match rate = conversions with a known `click_id` ÷ all conversions.
  - Module views come from server-side counts of `view_promotion`, kept in our DB; do not read GA4 back.
- **`/bo/afiliados/parceiros` (BO25).**
  - List and detail panel with tabs Configuração / Termos / Desempenho / Auditoria.
  - Activation checklist.
  - **LinkTester**: builds the deeplink with sample data and checks HTTP status, subid and dates. Test clicks are `is_test` and excluded from every number.
  - Pause is immediate. Old clicks keep being reconciled for the cookie window.
- **`/bo/afiliados/posicionamentos` (BO26).**
  - Switches.
  - Display conditions.
  - Kill rule.
  - Fixed rules shown locked (**RuleLock**).
  - A/B test panel (**AbResult**): end with a winner, extend, switch off.
  - The weekly suggestion callout.
  - "Novo posicionamento" and switching ON wait for the second approval (state on the states board).
- **`/bo/afiliados/conciliacao` (BO27).**
  - Today's import runs with "Importar agora" and "Enviar CSV".
  - Pending aging: ≤30, 31–60, 61–90, >90 days.
  - Tabs: Conversões / Não casadas / Estornos.
  - Manual match requires an evidence note and is audited.
  - Unmatched conversions count in received money but in no placement's RPM.
- **`/bo/afiliados/recebimentos` (BO28).**
  - Per network and month: approved, original currency and FX, received, difference with explanation, situation (received / expected / difference / below minimum), invoice.
  - Detail panel for differences: "Aceitar diferença com nota" or "Abrir chamado na rede".
  - Month-close checklist and "Fechar o mês" (`financeiro` or `admin`).
  - Export for accounting (CSV).
  - The FX rate is the one on the bank credit date; the original amounts are stored.
- **`/bo/afiliados/saude` (BO29).**
  - Deeplink tests.
  - Price APIs.
  - Rule audit (last 24 h).
  - The automatic-hide callout.
  - The kill switch card, visible only to `admin`.
- **`/bo/afiliados/lembretes` (BO30).**
  - Opt-in rate, messages sent, clicks, SAIR rate, estimated commission.
  - Templates per stage with their Meta approval status.
  - Fixed rules:
    - opt-in only;
    - at most 4 per trip;
    - SAIR stops everything;
    - send between 9h and 20h in the destination's time zone;
    - a stage pauses automatically when its SAIR rate passes 3%.
  - Message preview without the guest's name.
  - "Pausar todos os lembretes".
- **States** (board `24-30-affiliate-states`): no partners, import failed, partner paused, reversed conversion, A/B with insufficient data, `financeiro` viewing Parceiros (locked), terms forbid price, awaiting second approval.
- New backoffice components: **LinkTester, AbResult, RuleLock, MoneyStateBar** (estimated/approved/reversed/paid, never summed).
- Backoffice keeps no GA events (staff actions go to the audit log only).

## 6. Google Analytics (GTM → GA4), required, follows docs/analytics.md
Push events only through `track()` / `data-track` in `apps/web/src/lib/analytics.ts`. Add every event to the `TrackEvent` union with typed params.

Privacy:
- No guest or host names, phones, emails, documents, CPF/CNPJ, Cadastur numbers or free text.
- No exact dates. Use `days_ahead`, `nights`, `guests` (counts) and the `peak_date` key.
- Ids are stay codes, destination slugs or opaque ids. Money goes in `value` + `currency: 'BRL'`.

**a) `content_group`** (extend PD's mapping, or add it):
- `travel_home`, `travel_destination`, `travel_results`, `travel_peak_dates`, `stay`, `travel_checkout`, `trip`, `travel_invest`, `travel_hosts`, `travel_guide`, `how_we_earn`;
- `app_travel` on the app host.

Header clicks on "Viajar" send `select_content` with `content_type: nav`, `item_id: viajar`, `location: header|mobile_menu`.

**b) Changed events**
- `search`: from TripSearch it sends:
  - `transaction: 'stay'`;
  - `search_term` (destination slug, or `free_text` when no destination matched);
  - `travel_tab` (`stay`/`flight`/`car`/`tour`/`insurance`);
  - `has_dates`, `days_ahead`, `nights`, `guests`;
  - `location` (`travel_home`/`destination`/`results`).
- `view_search_results`:
  - `transaction: 'stay'`;
  - `results_count`, `verified_count`, `partner_count`;
  - `filters` (keys only);
  - `peak_date`.
- `view_item` for stays:
  - `item_category: 'stay'`, `transaction: 'stay'`;
  - `neighborhood` = region slug;
  - `booking_mode`, `source_kind`, `is_demo`;
  - `value` = total for the chosen dates (0 without dates).
- `generate_lead`, new `lead_type` values:
  - `stay_request` (with `booking_mode`, `nights`, `guests`, `value`);
  - `host_interest`;
  - `travel_alert` ("Avisamos quando abrir vaga").
- `whatsapp_click`: `location` includes `stay_request` and `host_contact`.

**c) New events**

| Event | When | Params |
|---|---|---|
| `select_item` (GA4) | Stay card clicked | `item_id`, `item_list_name` (`results`/`destination`/`peak_dates`/`travel_home`), `index`, `source_kind`, `sponsored` (bool) |
| `begin_checkout` (GA4) | Protected checkout opened | `item_id`, `nights`, `guests`, `value`, `currency` |
| `add_payment_info` (GA4) | Payment method chosen | `item_id`, `payment_type` (`pix`/`card`) |
| `purchase` (GA4, **server-side**) | Payment partner confirms payment | `transaction_id` (opaque booking id), `value` (total), `currency`, `protection_fee`, `items` (one item: stay code, `item_category: 'stay'`) |
| `refund` (GA4, server-side) | Refund confirmed | `transaction_id`, `value`, `currency` |
| `report_stay_problem` | Problem reported | `item_id`, `hours_after_checkin` |
| `submit_review` | Review sent | `item_id`, `rating` (1–5) |
| `view_promotion` (GA4) | Partner module ≥50% visible, once per page view | `promotion_id`, `creative_slot`, `partner`, `product` (`hotel`/`car`/`tour`/`flight`/`insurance`), `placement`, `content_group` |
| `select_promotion` (GA4) | Partner offer clicked | same + `position`, `price_bucket` |
| `affiliate_click` | `/ir/[click_id]` hit, sent before the redirect (`trackBeforeNavigation`) | `partner`, `product`, `placement`, `click_id`, `content_group` |
| `purchase_affiliate` (server-side) | Commission approved by the network | `partner`, `product`, `placement`, `click_id`, `value` (commission), `currency` |
| `trip_reminders_opt_in` | Reminder checkbox changed on confirmation | `item_id`, `opted` (bool) |
| `simulate_rental_income` | First change in the investment simulator | `search_term` (destination slug), `manager` (`self`/`company`), `property_kind` |
| `begin_host_signup` | "Anunciar minha hospedagem" | `location` |
| `host_onboarding_step` | Each onboarding step shown | `step`, `host_kind` |
| `host_verification_submitted` | Verification sent | `host_kind`, `docs_count` |
| `host_published` | First stay goes live | `host_kind`, `booking_mode` |
| `connect_calendar` | iCal import saved | `platform` (`airbnb`/`booking`/`other`) |
| `respond_booking_request` | Host acts on a request | `action` (`accept`/`decline`/`propose_dates`), `response_minutes` |
| `buy_featured_package` | Package bought | `package_id`, `value`, `currency`, `slots_left` |

- Server-side events use the GA4 Measurement Protocol. The `client_id` is captured from the `_ga` cookie at checkout and at the click, and stored with the booking or click. The API secret is an env var. Write no events when the secret is empty (CI, e2e).
- **GTM file and docs.**
  - Update `infra/gtm/casvitta-app-events.json`: the trigger regex, Data Layer Variables and parameter mappings for all new events and params, including the ecommerce `items` array. Regenerate it the same way as before.
  - Update docs/analytics.md: the events table and the container steps.
- **GA4 setup to describe in docs/analytics.md** (I apply it by hand):
  - key events: `generate_lead` (already), `purchase`, `affiliate_click`, `purchase_affiliate`, `host_published`, `buy_featured_package`;
  - custom dimensions: `content_group`, `travel_tab`, `booking_mode`, `source_kind`, `placement`, `partner`, `product`, `host_kind`, `peak_date`;
  - custom metrics: `nights`, `guests`, `results_count`, `verified_count`;
  - explorations:
    - "Search → stay → request/purchase" by destination;
    - "Partner module → click → commission" by placement;
    - "Host signup → verification → published".
- Backoffice host: no GA events.

**d) Analytics tests.**
- Unit tests for the new types and the params mapping.
- e2e (`apps/web/e2e/travel.spec.ts`) asserting the dataLayer receives:
  - `page_view` with the right `content_group` on every new route;
  - `search` from TripSearch;
  - `view_search_results` with `verified_count`;
  - `select_item`;
  - `generate_lead` (`stay_request`);
  - `view_promotion` once per module;
  - `affiliate_click` before the redirect;
  - the host funnel events.
- With the flag ON in the test environment: `begin_checkout` and `add_payment_info`, plus a server test that `purchase` is built with the right payload. The test calls are mocked.
- A test that fails if any param contains an email, a phone, a CPF/CNPJ pattern, a Cadastur number or a date string.

## 7. Tests and quality (in addition to §6d)
- Calendar:
  - rate-period resolution (package vs nightly, minimum nights);
  - iCal import/export round trip;
  - conflict detection;
  - re-read before accept/pay;
  - the 24 h hold;
  - the 30 min Pix hold.
- Money: totals with cleaning fee, deposit, protection fee and cancellation refunds (table tests in cents).
- Verification: an unverified host is never in search; a pousada without valid Cadastur cannot publish; badges match the documents.
- Ranking: partners never above the 3rd verified result; "Patrocinado" always marked; featured packages only inside their window and only when available.
- Aggregates: the N threshold hides blocks; noindex rules; sitemaps.
- Affiliate:
  - click ids are unique;
  - the redirect works without JS;
  - no personal data in clicks;
  - test clicks are excluded.
- Affiliate operation:
  - import idempotency;
  - CSV column validation (missing subid → failed run, nothing published);
  - matching with every unmatched reason;
  - manual match audit;
  - status transitions including reversals after close;
  - aging buckets;
  - RPM/EPC math;
  - A/B assignment stability and the minimum-days lock;
  - the kill rule suggestion;
  - FX and differences in payouts;
  - month close locking edits for that month;
  - the automatic hide when a rule audit fails;
  - the global kill switch with two-admin restore;
  - role permissions for `afiliados`/`financeiro`/`admin`/`leitura`;
  - reminders: max 4 per trip, SAIR, the time window, auto-pause at 3%.
- Screens: every state on the states boards, as Playwright screenshots at 390 and 1440 px.
- Accessibility: the chart has a table alternative; the calendar is keyboard-usable and its states are not shown by color alone.

## 8. How to work
1. **Plan first, and wait for my "go".** The plan covers:
   - §0 findings: partners, price APIs and terms; Cadastur source; the legal statement list; payment partner options with a recommendation; WhatsApp templates;
   - migrations;
   - final routes;
   - how requests reach hosts through the existing WhatsApp/conversations flow;
   - for each network, the reporting API or CSV format and the fields you will map (including how reversals and payments are reported);
   - how the backoffice role model gets `afiliados` and `financeiro`;
   - thresholds (N for medians, content for indexing);
   - the GA4 event list as you will implement it;
   - conflicts with CLAUDE.md or earlier prompts.
2. Then build in this order, one commit per phase, on branch `feat/travel`. Do not push.
   - **TR-A:** "Viajar" in the nav; `/viajar` home with TripSearch; the `travel` domain; destinations and peak dates; demo seed; analytics plumbing (`content_group`, new types, GTM file).
   - **TR-B:** destinations, results, peak-date pages, the stay page in WhatsApp-request mode, `/viajar/seguranca`, SEO (sitemaps, JSON-LD, indexing rules).
   - **TR-C:** hosts: landing, onboarding and verification, app calendar, prices, requests, iCal, and the backoffice verification queue.
   - **TR-D1:** partner layer on the site: partners and placements tables, `/ir/` redirect, PriceCompareRow, AddonCard, TripPlanner, `/como-ganhamos-dinheiro`.
   - **TR-D2:** backoffice affiliate operation, part 1: roles, nav, BO25 Parceiros (LinkTester), BO26 Posicionamentos and A/B, BO24 Visão geral.
   - **TR-D3:** money: import jobs, BO27 Conciliação, BO28 Recebimentos and month close, `purchase_affiliate`.
   - **TR-D4:** BO29 Saúde e regras (link checks, price-API metrics, rule crawler, auto-hide, kill switch) and the trip reminders with BO30.
   - **TR-E:** investment pages and the simulator.
   - **TR-F:** protected booking behind the OFF flag (checkout, confirmation, Minha viagem, payouts, problems, reviews, server-side purchase/refund); host dashboard; featured packages.
3. Rebuild the UI from `packages/ui` and the tokens; the mockups' inline styles are references only.
4. At the end:
   - update docs/analytics.md, docs/research/travel-sources.md and docs/mockups/travel/README.md;
   - record deviations in docs/mockups/DEVIATIONS.md;
   - list what I must do by hand:
     - partner program sign-ups and API keys;
     - the reporting API credentials per network, and which programs need a monthly CSV;
     - who gets the `afiliados`, `financeiro` and `admin` roles;
     - the payment partner decision and contract;
     - legal confirmations of the statements in §0.3;
     - WhatsApp template approval;
     - GTM import (Merge, never Overwrite);
     - GA4 key events, dimensions, metrics and the Measurement Protocol secret;
     - the threshold values;
     - turning the launch and protected-booking flags on.
```
