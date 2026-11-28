# Mockups — Casvitta Viagens (travel and vacation rentals)

These are approved designs exported from the Casvitta design canvas (pages "Viajar" and "Temporada"). Each board exists as:

- `.png`: what it should look like;
- `.html`: exact markup, inline styles and pt-BR copy.

The build instructions are in `docs/prompts/PROMPT_TRAVEL_BUILD.md`.

## How to use them

The rules from `docs/mockups/README.md` apply.

- Rebuild everything with `packages/ui` components and tokens. Never paste inline styles or hex values.
- All names, prices, ratings, partners ("Booking.com", "Expedia", "[Parceiro de pagamentos]", "[Parceiro de passeios]"), CRECI numbers and counts are examples. The yellow "Demonstrativo" badge appears only when the data is demo data.
- The public header and footer are the site's existing ones (`MarketplaceNav`, `site-nav.ts`), with one new top-level item: **Viajar** with a "Novo" badge.
- If a mockup conflicts with CLAUDE.md, DESIGN_SYSTEM.md, a data/privacy rule or the build prompt, those win. Flag the conflict.

### Temporada boards

The "Temporada" boards (`TP*`, `TI1`, `TB*`, `TM0`) were designed before the Viajar unit existed. Read them with these differences:

- Their header has no "Viajar" item and their breadcrumbs say "Temporada". Use the current header and the `/viajar/...` routes from the prompt.
- They show the **phase-1 mode**: the guest sends a request over WhatsApp and pays the host directly under a contract. Casvitta takes no payment.
- The `VG5`/`VG6` boards show the **phase-2 mode**: a protected booking paid through a payment partner.
- The same stay page supports both modes. The mode is decided per listing (`booking_mode`).

### Main home

`VG1` is the main home: Comprar and Alugar only, with no travel in the search box. The existing home already matches it. The only change is the new "Viajar" item in the header and in the mobile menu (the mobile menu is shown in `11-states-components/travel-states-components`).

## Boards

| Folder | What | Route / where | Files |
|---|---|---|---|
| `00-overview` | Unit map: journeys, phases and rules; where each partner appears and how it is measured; the vacation-rental model (travel → data → investment → broker); how the affiliate operation runs (rhythm, roles, KPIs, fixed rules) | — | travel-map, monetization-map, vacation-rental-model, affiliate-operations |
| `01-main-home-and-nav` | Main home: Comprar/Alugar only, "Viajar · Novo" in the header | `/` | main-home-desktop, main-home-mobile |
| `02-travel-home` | Travel home with the search box: tabs Hospedagem / Voos / Carros / Passeios / Seguro viagem. Below it: trending destinations, "Tudo para a viagem", trip types, peak dates, trust, regions, host call to action | `/viajar` | travel-home-desktop, travel-home-mobile |
| `03-destination` | "Onde ficar em [cidade]": regions, nightly price by month, events, tours, how to get there. Variants: the trip planner with partner offers, and the guide by beach and profile | `/viajar/[uf]/[cidade]` | destination-desktop, destination-mobile, destination-trip-planner-desktop, destination-by-beach-desktop |
| `04-results` | Mixed results with a source badge, filters and "Patrocinado"; the partner hotel price-compare row; the peak-date page (Réveillon) | `/viajar/[uf]/[cidade]/hospedagens`, `/viajar/[uf]/[cidade]/[data-forte]` | results-*, results-partner-compare-*, peak-dates-* |
| `05-stay` | Stay page. Protected mode: total price box, verified host, reviews from paid stays only, nearby places, add-ons. WhatsApp-request mode: prices by period, deposit, condo statement | `/viajar/hospedagem/[codigo]` | stay-protected-*, stay-addons-desktop, stay-whatsapp-request-* |
| `06-booking-and-trip` | Checkout (Pix/card through the payment partner); confirmation with the trip planner and WhatsApp reminders (opt-in); "Minha viagem" with documents, payout timeline and problem report | `/viajar/hospedagem/[codigo]/reservar`, `/viajar/reserva/[codigo]`, `/minhas-viagens/[codigo]` | checkout-*, confirmation-planner-*, my-trip-* |
| `07-invest` | Return by destination (table) and the single-property simulator | `/viajar/investir`, `/viajar/investir/[uf]/[cidade]` | invest-by-destination, invest-simulator |
| `08-hosts` | Hosts landing; onboarding with verification (CPF/CNPJ, Cadastur, CRECI); host dashboard; peak-date featured packages | `/viajar/anunciar`, `/viajar/anunciar/cadastro`, app `/app/viagens`, `/app/viagens/destaques` | hosts-landing, host-onboarding-verification, host-dashboard, host-peak-date-packages |
| `09-host-calendar` | Calendar and prices by period; booking requests (accept, contract, deposit); iCal sync with Airbnb and Booking | app `/app/imoveis/[id]/temporada`, `/app/viagens/pedidos`, `/app/imoveis/[id]/temporada/sincronizar` | calendar-and-prices, booking-requests, ical-sync |
| `10-trust` | "Como alugar temporada sem cair em golpe" | `/viajar/seguranca` | avoid-scams-guide |
| `11-states-components` | Travel states: zero verified results, dates taken, pending Pix, refund, problem on arrival, unverified host, mobile menu with Viajar. Affiliate states: partners only, failed partner price, outbound interstitial, "Como ganhamos dinheiro". New components: SourceBadge, ProtectedBadge, TripSearch, StayPriceBox, PriceCompareRow, AddonCard, TripPlanner, AffiliateDisclosure | — | travel-states-components, affiliate-states-components |
| `12-english-phase-3` | Reference only (phase 3): the stay page in English with a reference price in US$ and machine translation marked "Feito por IA". Do not build now | — | stay-english-mobile |

Backoffice screens for the affiliate operation are in `docs/mockups/backoffice/` (BO24–BO30). There is no mockup for the staff host-verification queue in the backoffice. The prompt says how to handle that.
