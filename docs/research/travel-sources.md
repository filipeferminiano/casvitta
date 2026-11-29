# Travel sources — partners, verification, legal, payments, data (Milestone TR §0)

Researched 28/11/2026. "Unverified" = only seen in third-party sources or behind a partner login; confirm in the partner dashboard/contract before a partner leaves `in_approval`. Every number here becomes a `partners` row the staff edit in BO25, never a code constant.

## 1. Partner programs

| Partner | Network | Commission | Cookie | Price/availability API for affiliates | Deeplink / subid | Prices: show / store / aggregate |
|---|---|---|---|---|---|---|
| Booking.com | CJ (signup page routes "your region" to CJ; Brazil not named — unverified). Booking cut thousands of direct partners in 05/2025 | ≈4% of stay (Awin AU page); other sources quote a share of Booking's margin (unverified) | 30 d (unverified) | Demand API, only for "Managed Affiliate Partners" (approval) | CJ deeplink with `sid` (unverified); Booking `aid`/`label` (unverified) | Secondary source: terms forbid using content for price comparison. **Treat as not allowed** until the contract says otherwise → `price_display_allowed=false`, no aggregates |
| Expedia / Hoteis.com | Expedia Group Affiliate Program (direct) | In dashboard only ("Key Commission Terms") | 7 d | Rapid API: approval + key/secret + launch review (member-only rates behind login) | Program link builder; subid param to confirm | Rapid allows showing rates after launch review; storing/aggregating to confirm |
| DiscoverCars | Direct and Awin (merchant 90743) | 70% of its profit + 30% of Full Coverage (≈€19/booking is a typical outcome, unverified) | 365 d | No | Direct: `?a_aid=…&data1={click_id}` (as on BO25); Awin: `clickref` | Link only (no API) |
| Rentcars | Awin Brazil (merchant 114348) | 4.5% (cashback publishers) / 1% (coupon) — our category to confirm | 30 d last click | No | Awin `clickref` | Link only. Confirmed only after the rental, up to 120 d after return |
| Assist Card | Direct (2025) | ≈40% reported (unverified) | unverified | Quote (to confirm) | unverified | To confirm |
| Allianz Travel BR (alternative) | Awin (merchant 24143) | 8% CPA | 30 d | No | Awin `clickref` | Link only |
| Viator (tours) | Direct (also on Awin, 4% default) | 4–8% (unverified above 4%) | 30 d | Partner API "Basic Access" at signup: content + availability, no booking | `?pid=P…&mcid=…&medium=link&campaign={click_id}`; `campaign` returns as `campaignValue` in booking reports | Availability yes; price display per API terms (confirm) |
| GetYourGuide | Awin (18925) | 7% base (Awin); 8% elsewhere | 30 d | unverified | Awin `clickref` | Distribution terms forbid systematic extraction (incl. reviews) |
| Civitatis | Direct | 8–10% by volume | 30 d | unverified | unverified | Strong Brazil coverage (/br). Needs a live travel site to apply |
| Skyscanner (flights) | Impact | up to 20% (unverified) | 30 d (unverified) | Self-serve API closed | Impact `subId1` | Link only |
| Travelpayouts / Aviasales (flights) | Travelpayouts (direct network) | ≈1–3% (Kiwi via TP ≈3%) | per program | Data API on request | `marker` + `sub_id`; Links API `POST /links/v1/create` | Link only until API terms read |

Sources: booking.com/affiliate-program/v2, skift.com 30/05/2025, developers.booking.com/demand, creator.expediagroup.com, help.creator.expediagroup.com/…/13164005434519, developers.expediagroup.com/rapid/setup/launch-requirements, discovercars.com/affiliate, ui.awin.com/merchant-profile/{90743,114348,24143,11018,18925}, partnerresources.viator.com (golden-path, booking-reporting-guide), civitatis.com/en/affiliates, support.travelpayouts.com (203955653, 25289759198226, 360019864079).

**Disclosure rules:** not confirmed for any program. We disclose everywhere anyway (fixed rule: AffiliateDisclosure on every module + `/como-ganhamos-dinheiro`).

**Consequence for the UI at launch:** almost every placement starts in the AF8 "no price" state (link without price). PriceCompareRow shows prices only for partners with `price_display_allowed=true` **and** a working price API (Expedia after Rapid approval; Viator availability). No partner site is scraped.

### Commission reporting per network (what the import maps)

| Network | Method | Fields mapped → `affiliate_conversions` | Reversals / payment |
|---|---|---|---|
| Awin | `GET api.awin.com/publishers/{id}/transactions/` (token) | `id`→partner_order_id, `clickRefs.clickRef`→click_id, `transactionDate`→sale_date, `saleAmount.amount/currency`, `commissionAmount.amount/currency`, `commissionStatus` pending/approved/declined/deleted | declined/deleted → `reversed`; `paidToPublisher`/payment ref → `paid` (confirm field name) |
| CJ | GraphQL `commissions.api.cj.com` `publisherCommissions` (personal access token) | `commissionId`/`actionTrackerId`, `orderId`, `shopperId`/`sid`→click_id (confirm which echoes the subid), `postingDate`, `saleAmountPubCurrency`, `pubCommissionAmountPubCurrency`, `actionStatus` | corrections arrive as new records with negative amounts → `reversed`; payment via `validationStatus`/payment report (confirm) |
| Impact | Partner Actions API + ActionUpdates (postback recommended) | `Id`, `SubId1`→click_id, `EventDate`, `Amount`, `Payout`, `State` PENDING/APPROVED (+ reversed state, unverified) | `DeltaPayout` < 0 / reversed state → `reversed` |
| Travelpayouts | Statistics API `/statistics/v1/execute_query` (`X-Access-Token`) | `sub_id`→click_id, booking id, price, profit, state | per state |
| Direct programs without API (DiscoverCars, Assist Card, Civitatis…) | Monthly **CSV upload** in BO27 with a per-partner column map; required columns: order id, subid, sale date, sale value, commission, currency, status | same | status column |

Personal data that networks may send (customer name, email, country) is dropped at parse time and never stored.

## 2. Host verification sources

- **CNPJ:** reuse the Receita job (`apps/api/app/jobs/receita_cnpj.py`) — the host's CNPJ is looked up in the loaded companies table; situação cadastral ativa + CNAE recorded on the document check.
- **Cadastur:**
  - The public lookup exists (the MTur points travelers to it); the exact URL/filters are unverified.
  - Open data: CSVs per category on dados.turismo.gov.br, last updated 10/2021, some marked ODbL. A current *meios de hospedagem* dataset is not confirmed.
  - The API is only for public bodies (Conecta gov.br).
  - **Plan:** host types number + expiry; staff verify manually on the public lookup in the BO queue (evidence note). Revisit if a current dataset appears.
- **CRECI:** reuse `domains/backoffice/creci.py` — a broker host links to their `broker_profiles` row; badge only when `creci_verified_at` is set.
- **Ownership (individual owners):** document upload (private storage) + manual staff review.

## 3. Legal statements (copy file: `apps/api/app/domains/travel/legal_statements.yaml`, each with `source` and `verified_at: null` until the owner confirms)

| Key | Statement (proposed copy basis) | Source | Status |
|---|---|---|---|
| `temporada_90_days` | Temporada = residência temporária, contrato de até 90 dias | Lei 8.245/1991 art. 48 (planalto.gov.br/ccivil_03/leis/l8245.htm) | Confirmed by text |
| `temporada_advance_rent` | Pode-se cobrar o aluguel antecipadamente, de uma vez | Lei 8.245/1991 art. 49 (exception to art. 20) | Confirmed by text |
| `cadastur_required` | Pousadas e hotéis precisam de Cadastur (válido por 2 anos) | Lei 11.771/2008 arts. 22–23 (l11771.htm) | Confirmed by text |
| `platform_cadastur` | **New risk:** art. 22 §6 (Lei 14.978/2024) — providers offered on digital platforms must be registered, with liability for provider **and platform**; art. 23 now covers "tácito ou expresso" contracts | Lei 11.771 art. 22 §6, art. 23 | Needs a lawyer: may reach residential stays offered on Casvitta |
| `guest_registration` | FNRH digital, obrigatória para meios de hospedagem no Cadastur | Lei 11.771 art. 26; Portaria MTur 41/2025 (14/11/2025) | Applies to lodging businesses. Residential temporada: secondary sources say not covered — Portaria not read in full. Copy must not say "exigido por lei" for residential stays |
| `condo_short_term` | Uso por temporada recorrente via plataforma pode depender de aprovação de 2/3 dos condôminos | CC art. 1.351 (Lei 14.405/2022) for 2/3; STJ REsp 2.121.055 (2ª Seção, 07/05/2026); REsp 1.819.075/RS and 1.884.483/PR (2021) | Court = **STJ**, quorum = **2/3** correct. But **Tema 1.443** (affected 09/2026, nationwide suspension) has no thesis yet → copy must say the matter is pending |
| `ibs_cbs_threshold` | Pessoa física vira contribuinte se, no ano anterior, receita de locação > R$ 240 mil **e** > 3 imóveis (valor corrigido pelo IPCA) | LC 214/2025 art. 251 §1 I, §§2, 5 (updated by LC 227/2026) | Confirmed by text; it is "e", both conditions |
| `ibs_cbs_hotel_rules` | Locação residencial de até 90 dias por contribuinte segue as regras de hotelaria | LC 214/2025 art. 253 (+§§1–2 by LC 227/2026) | Boards cite 251 for this — the correct article is **253** |

Pages showing a statement with `verified_at = null` stay behind `TRAVEL_PUBLIC` (launch flag).

## 4. Protected booking — payment partners

| Partner | Custody / hold then release | Pix split | Host (recipient) KYC | Fees (headline) |
|---|---|---|---|---|
| **Asaas** | Yes: escrow account per subaccount (`POST /v3/accounts/{id}/escrow`, `daysToExpire`), release via API | Yes | Subaccount per host, CPF or CNPJ | Pix R$ 0,79–1,59 per transaction (page ambiguous); split/subaccount fees to confirm |
| Pagar.me (Stone) | `transfer_enabled` on recipient; hold-until-release not documented | Yes | CPF/CNPJ, address, income, bank account of the same holder (BCB Circ. 3.978/20) | Card 2,39–3,99% + R$ 0,40 (unverified) |
| Mercado Pago | `money_release_days` unverified; 1:1 split cannot fully refund if seller lacks balance | Yes | Seller OAuth | MP fee + marketplace_fee |
| Stripe Connect BR | Pix invite-only for BR; stricter verification for BR connected accounts since 07/2026 | Limited | Heavy | — |
| Efí | Split only between Efí accounts | — | Efí account | — |
| PagBank, Iugu, Zoop | custody unverified | — | — | — |

**Recommendation: Asaas** — the only one with documented per-recipient escrow + Pix split + API release, matching "pay host 24 h after check-in". Before contracting confirm: card + escrow, refunds while held, split/subaccount fees. Fallback: Pagar.me if cards/installments dominate. Built against a new `escrow_payments` port (the existing `payments` port is subscription-only).

## 5. WhatsApp templates to submit (category: utility, pt_BR)

| Name | When | Variables (no guest name in reminders preview) |
|---|---|---|
| `travel_request_received` | Guest sent a request (to guest) | stay code, dates, guests |
| `travel_request_new_host` | New request (to host) | stay code, dates, guests, total |
| `travel_booking_confirmed` | Host accepted / payment confirmed | booking code, check-in date/time |
| `travel_reminder_d30` | D-30 | destination, booking code, link to Minha viagem |
| `travel_reminder_d7` | D-7 | destination, check-in date, link |
| `travel_reminder_d2` | D-2 | check-in time, arrival-instructions link |
| `travel_reminder_d1_after` | D+1 | stay code, link to report a problem / review |
| `travel_request_accepted` | Host accepted: dates held 24 h (to guest) | stay code, check-in, check-out |
| `travel_request_declined` | Host declined (to guest) | stay code |
| `travel_request_new_dates` | Host proposed other dates (to guest) | stay code, check-in, check-out |

Each reminder ends with "Responda SAIR para não receber mais". Partner offers inside reminders would make them **marketing** (Meta recategorizes mixed content) — keep reminders utility-only and put partner offers on the linked Minha viagem page. Opt-in: explicit checkbox on the confirmation page, stored as a consent (purpose `trip_reminders`). Pricing: per message since 01/07/2025; utility inside the 24 h window is billable since 01/10/2026.

## 6. Other data

- **Climate:** INMET Normais Climatológicas 1991–2020, portal.inmet.gov.br/normais (summary PDF …/uploads/normais/NORMAISCLIMATOLOGICAS.pdf). Bulk-file URL and **license unverified** — import once by hand into a seed, cite "Fonte: INMET".
- **Nearby places:** OpenStreetMap via Overpass. Attribution "© colaboradores do OpenStreetMap" + ODbL notice wherever shown (osmfoundation.org/wiki/Attribution). Nominatim ≤ 1 req/s with an identifying UA; Overpass public instance, identify client. Fetch once per stay at publish time and cache; never at page render.
