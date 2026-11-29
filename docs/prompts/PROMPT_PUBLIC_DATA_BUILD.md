# Prompt for Claude Code — Milestone PD: public data (IPTU register, building permits, Banco Central, GeoSampa/IBGE) + Google Analytics

Paste the block below into Claude Code at the repo root. It builds on SEO-1, SEO-2 and SEO-3 (`docs/PROMPT_SEO_DATA_PAGES.md`, `docs/PROMPT_SEO_STREET_PAGES.md`, `docs/prompts/PROMPT_SEO_PAGES_BUILD.md`), the CRM build (`docs/prompts/PROMPT_CRM_BUILD.md`) and the backoffice (`docs/prompts/PROMPT_BACKOFFICE_BUILD.md`).

---

```
Milestone PD: bring six official public sources into Casvitta and build the pages, blocks, broker features and backoffice screens designed in docs/mockups/public-data/, with Google Analytics (GTM → GA4) tracking specified below. Read CLAUDE.md, docs/DESIGN_SYSTEM.md, docs/analytics.md, docs/PROMPT_DESIGN_PUBLIC_DATA.md (the design brief) and docs/mockups/public-data/README.md first; they are binding. Where this prompt changes an earlier SEO rule, this prompt wins and you update that code and its tests.

## Why
The SEO pages are strong on prices paid (ITBI) but thin where sales are few. Official data fills the gaps and creates new searches we can rank for, each with a lead:
- the IPTU register completes building and street pages and makes the valuation tool more accurate (owner leads);
- building permits give a "what is being built here" page (buyer/investor interest, and a developer list for the future Developer OS);
- Banco Central rates keep every simulator honest and power a "juros hoje" page (rate-alert leads);
- GeoSampa/IBGE make the neighborhood guide buildable and add "O que tem perto" to listings;
- the broker's "Relatório de mercado" turns all of it into a listing-capture tool.

## Scope
In: ingestion and refresh for 6 sources, aggregates, 3 new public page types, blocks on 6 existing pages, 2 broker-app features, 2 backoffice screens, GA4 tracking, sitemaps/indexing, tests.
Out: other cities (keep `city` as a dimension everywhere), AI-written public copy, sending messages to developers, credit offers, ranking places or people.

## 0. Sources — verify before coding
For each source, find the current official download or API, read its data dictionary and license, and record in `docs/data-sources/public-data.md`:
- URL;
- format and encoding;
- update cadence;
- row counts;
- fields used and fields dropped;
- license and attribution text.

Put a fixture of real rows (personal columns removed) in `apps/api/tests/fixtures/public_data/`. Do not trust the field lists below blindly.

1. **IPTU register (Prefeitura de São Paulo / GeoSampa, TPCL).**
   - If SEO-2's IPTU ingestion already exists, reuse it and extend it. Otherwise implement it as in `docs/PROMPT_SEO_STREET_PAGES.md` §1–§3.
   - Drop taxpayer name and CPF/CNPJ in the reader, before persistence, and keep the test that proves it.
   - Fields: address, lot, SQL, built area, land area, year, use, padrão, floors.
2. **Building permits and occupancy certificates** (Prefeitura de São Paulo open data on licensing: alvarás de aprovação/execução and Certificado de Conclusão).
   - Fields: process number, address, kind of work, use, units and floors when given, built area, company (name + CNPJ), issue date.
   - Map the stage: Aprovado (approval permit), Em obra (execution permit, no certificate yet), Concluído (habite-se). Document the rule.
3. **Banco Central do Brasil.**
   - SGS series for Selic, IPCA and the average real-estate financing rate.
   - The "taxas de juros por instituição financeira" dataset (Olinda API) for real-estate financing at market and regulated rates.
   - Look up and document the exact series codes and endpoints; do not guess them.
4. **GeoSampa layers:** metro/train stations and lines, bus corridors, public schools, health units (UBS/AMA/hospitals), parks, bike lanes, street markets.
5. **IBGE Censo 2022 aggregates:** population, households, age bands, average household income. Aggregate to our neighborhoods; document the census-tract → neighborhood rule. Never store or show tract-level results on pages.
6. **Receita Federal CNPJ** for developers: reuse the existing Receita job from prospecting.

Optional: INEP IDEB, shown only with its source and year. Skip it if the join is weak.

## 1. Data model and pipeline (apps/api, new domain `public_data`)
- **Registry and runs.**
  - `public_data_sources`: key, name, license, attribution text, cadence, next run.
  - `public_data_runs`: source, started/finished, status, rows read/accepted/rejected, change summary JSON, pages affected, error.
  - `public_data_rejects`: run, raw identifier, reason; keep 90 days.
- **Jobs.**
  - One job per source, idempotent, streaming, with a dry-run mode.
  - After each run: rebuild the affected aggregates, revalidate the affected pages (`/api/revalidate`), and submit changed indexable URLs through the existing IndexNow/sitemap flow.
  - Record the counts for the backoffice.
- **IPTU aggregates.**
  - `building_facts`: per condominium/lot. Year, floors, units, typical built area (p25–p75, rounded to 5 m²), list of distinct unit areas (rounded to 1 m², only when ≥ 3 units share it), padrão (mode), use (residencial / comercial / misto with counts).
  - Street stock: houses vs apartments, typical lot size.
  - Neighbor-buildings year range and median per street.
- **Permits.** `building_works` (address normalized to a number range, stage, use, units, floors, area, company_id, dates, neighborhood/street ids, coordinates if available) and `developers` (CNPJ, name, status from Receita, waitlist link, staff status, notes).
  - The process number and CNPJ are stored but never sent to public endpoints.
- **Rates.** `rate_series` (series, date, value) and `bank_rates` (institution, modality, period start/end, rate a.a.), plus a `current_market_rate` view: the latest weekly average, the 4-week and 12-month deltas, and a `late` flag when the source is older than the cadence + tolerance (config).
- **POIs and census.** `pois` (kind, name, line refs, lat/lng, area_m2 for parks) and `neighborhood_census` (population, households, age bands, income, year).
  - Use the geo stack the repo already has. If there is none, store lat/lng and compute straight-line distance in SQL/Python; do not add PostGIS without asking.
  - Walking minutes = straight-line metres ÷ 80, rounded, always labeled "Distâncias aproximadas, em linha reta".
- **Privacy rules (tests for each).**
  - Never expose a unit, an owner, a unit's valor venal or IPTU bill, a SQL, a matrícula or a process number on public endpoints.
  - Census and income only per neighborhood.
  - No ranking fields ("best", "safest") anywhere.
  - Price medians keep the existing gate (`MARKET_MIN_PRICE_GROUP`).

## 2. Public pages and blocks (apps/web, server-rendered main numbers)
Follow the mockups for layout, copy and states; follow docs/DESIGN_SYSTEM.md for tokens. Every public-data block shows a SourceLine ("Fonte: … · Atualizado em dd/MM/aaaa") from the source registry, never hard-coded.

- **01 IPTU** (`01-iptu-register`).
  - Building page: "Sobre o prédio" FactGrid right after the hero, with the generated lead sentence and the neighbor-buildings line. States: full; register but no ITBI; not matched (block hidden); misto.
  - Valuation tool: UnitAreaPicker after the address is chosen (building → list of areas + "Outra área"; house → prefilled with "Confira a área"; not matched → current flow). The result shows "Área usada: 68 m² (cadastro da Prefeitura | informada por você)".
  - Street page: BuildingsOnStreetTable sorted by street number, paginated at 20, with the houses-only and none states.
- **02 Permits** (`02-building-permits`).
  - New route `/obras/[cidade]/[bairro]`: StatTiles, ConstructionCard list, WorksMap, filters by stage/use/size via query params that canonicalize, interest LeadAlertForm, internal links, and the 4 states.
  - Every card carries "Informação pública da Prefeitura. A Casvitta não vende unidades desta obra." No prices, no renders, no "à venda".
  - Block "Obras no bairro" (max 3) on `/preco-m2/…/[bairro]` and `/rua/…`.
  - Index the page only with ≥ 1 work in 24 months; otherwise noindex and keep the "5 latest older ones" state.
- **03 Banco Central** (`03-central-bank-rates`).
  - New route `/juros-financiamento-imobiliario` with RateHero, RateHistoryChart (with a table toggle and an accessible table), BankRatesTable (alphabetical by default, sortable, no "melhor"), FinancingSimulation prefilled with the current average, rate-alert LeadAlertForm and the explainer H2s.
  - States: normal; late (yellow-50 note, numbers still shown); bank list unavailable (block hidden); error.
  - Every simulator (`/financiamento/…`, property detail, home) uses `current_market_rate` as the default and shows the RateSourceLine, with an edited state "Taxa informada por você". All math stays in `core/finance.py`.
- **04 GeoSampa/IBGE + SEO #8** (`04-neighborhood-guide`).
  - New route `/bairros/[cidade]/[bairro]` ("Morar na …").
  - The page has:
    - map with LayerChips (keyboard-operable, every layer also listed as text);
    - Transporte with LineChips in ink, never official line colors;
    - Escolas e saúde (IDEB only with source/year);
    - Parques;
    - "Quem mora aqui" (IBGE, one income number for the neighborhood, no map of income);
    - Quanto custa;
    - Vila Mariana vs. neighbor table;
    - listings (Casvitta only, CRECI, Patrocinado only inside the listings block);
    - editorial slot with author line;
    - neighbor links.
  - The editorial text is written by a person and stored in the CMS/pages table the backoffice already uses (`/bo/paginas`).
  - Without editorial text the page is noindex, out of the sitemap, and shows nothing of the slot publicly (the dashed state is only an admin preview).
  - NearbyBlock (max 6, full/partial/none) on `/imovel/[slug]` and the building page.
  - Search: filter chip "Perto do metrô (até 1 km)" and the PropertyCard badge "N min do metrô".
- **Structured data:** BreadcrumbList on all; Place for the guide; no fake ratings. Sitemaps: add the new routes to the city sitemaps with the indexability rules above.

## 3. Broker app — Relatório de mercado (`05-market-report`)
- **Builder.** Route `/app/imoveis/[propertyId]/relatorio` and an entry from an owner contact.
  - ReportBlockPicker (6 blocks, on by default, disabled with a reason when data is missing) and a live ReportPreview.
  - "Mensagem para o proprietário" with an optional "Sugerir texto" through the existing LLM integration. The draft carries "Feito por IA" and may only use numbers present in the report: validate this and reject drafts with other numbers.
  - Actions: copy link, PDF, "Enviar pelo WhatsApp" (opens `wa.me` with the link; Casvitta sends nothing).
- **Public page** `/relatorio/[token]`.
  - Unguessable token, noindex, no login, mobile first.
  - The broker contact is the only action. Every block has its SourceLine.
  - Expires after 30 days with the expired state.
  - Views are counted server-side; ReportViewsLine shows "Visto N vezes · último em …".
- **Plan gate.** The plans that include the report are not decided. Add entitlement `market_report` in the plan config (default: off), the locked state from the mockup (block list visible, greyed preview with no data), and the "Ver planos" link.
- **Início cards.** "Prédios novos na sua região" (3 states) and "Juros esta semana".

## 4. Backoffice (`02-building-permits/backoffice-developers`, `06-backoffice-data-sources`)
- **`/bo/incorporadoras`.**
  - DeveloperTable: name + CNPJ, works and units in 24 months, neighborhoods, last permit, status.
  - Filters and a side panel with the developer's works.
  - Actions "Marcar como contatada" and "Adicionar nota", both audited. No messaging.
  - Read-only roles see no actions.
  - Link the status to the `/incorporadoras` waitlist.
- **`/bo/dados-publicos`** (menu Configurações).
  - SourceStatusTable: last and next refresh, read/accepted/rejected, status Em dia / Atrasado / Falhou / Atualizando, license and attribution.
  - RunHistoryPanel: runs, the change summary, the first 20 rejects with "Baixar rejeitados (CSV)", and pages affected / sent to search engines.
  - "Atualizar agora" with a confirm dialog that states the usual duration. Only `admin` and `operations` may refresh; the others read only. Every action is audited.

## 5. Google Analytics (GTM → GA4) — required, follows docs/analytics.md
Push events only through `track()` / `data-track` in `apps/web/src/lib/analytics.ts`; add every new event to the `TrackEvent` union with typed params. Privacy rules from docs/analytics.md apply:
- no names, phones, emails or free text;
- no address typed by the user, SQL, process numbers or CNPJ;
- ids are page slugs or opaque ids;
- money is in `value` + `currency: 'BRL'`.

**a) `page_view`:** add `content_group` to every marketplace and landing page, mapped from the route in one place. Values:
- `building`, `street`, `valuation`, `itbi_calculator`, `neighborhood_price`, `financing`, `listings`, `works`, `rates`, `neighborhood_guide`, `property`, `market_report_public`, `other`.

On the app host use `content_group = app_<section>`. Keep `page_title` empty on the app host.

**b) New events**

| Event | When | Params |
|---|---|---|
| `view_public_data` | A public-data block is 50% visible for the first time on the page (IntersectionObserver, once per block per page view) | `source` (`iptu`/`permits`/`bcb`/`geosampa`/`ibge`), `block` (`building_facts`, `buildings_on_street`, `works_list`, `works_block`, `rate_hero`, `bank_rates`, `rate_chart`, `nearby`, `guide_transport`, `guide_schools`, `guide_parks`, `guide_census`), `state` (`full`/`partial`/`empty`/`late`), `content_group` |
| `select_unit_area` | Owner picks an area in UnitAreaPicker | `area_source` (`register`/`user`), `area_band` (`ate-50`/`50-80`/`80-120`/`120-mais`), `options_count` |
| `view_valuation_result` | Valuation result shown (if an equivalent event already exists, extend it instead) | `confidence` (`alta`/`media`/`baixa`), `area_source`, `content_group` |
| `filter_works` | Filter changed on /obras | `stage`, `use`, `size`, `results_count` |
| `select_content` (GA4 recommended) | Internal link from a data block: "Ver todas as obras", neighbor guides, price/valuation links from the guide, building row on a street, "Ver detalhes" on broker cards | `content_type` (`works_block`, `guide_link`, `building_row`, `rates_card`, `new_works_card`, …), `item_id` (target slug), `content_group` |
| `sort_bank_rates` | Column sorted in BankRatesTable | `column`, `direction` |
| `toggle_rate_table` | "Ver como tabela" on the rate chart | `shown` (bool) |
| `edit_rate` | User changes the rate in any simulator | `rate_source_from` (`bcb`), `delta_bps` (int), `content_group` |
| `toggle_map_layer` | Layer chip toggled on the guide map | `layer`, `active` (bool) |
| `view_market_report` | Public report opened (also counted server-side) | `report_id` (opaque), `blocks_count`, `expired` (bool) |
| `report_toggle_block` | Broker toggles a block in the builder | `block`, `enabled` (bool) |
| `report_suggest_text` | "Sugerir texto" used | `accepted` (bool, sent when the draft is kept) |
| `share` (GA4 recommended) | Broker shares the report | `method` (`whatsapp`/`link`/`pdf`), `content_type` (`market_report`), `item_id` (property id) |
| `view_locked_feature` | Locked state shown | `feature` (`market_report`), `plan` |

**c) Changed events**
- `simulate_financing`: add `rate_source` (`bcb`/`user`), `system` (`sac`/`price`) and `content_group`. Add `rates` as an allowed `item_id` source.
- `generate_lead`: add `intent` and `content_group`. New `lead_type` values:
  - `works_interest` (/obras),
  - `rate_alert` (/juros…),
  - `neighborhood_guide` (/bairros),
  - `valuation` (keep the existing value if there is one).
- `select_plan`: allow `location = market_report_lock`.
- `view_search_results`: the `filters` string includes `near_metro` when the chip is on.

**d) GTM and GA4 setup.**
- Update `infra/gtm/casvitta-app-events.json`: add the new events to the "App events" trigger regex, and add Data Layer Variables and GA4 event-tag parameter mappings for every new param.
- Regenerate the file the same way as before and document the change in docs/analytics.md (events table, container steps).
- GA4 configuration to describe in docs/analytics.md (I will apply it manually):
  - key events: `generate_lead` (already), `share`;
  - custom dimensions: `content_group` (built-in in GA4, verify), `source`, `block`, `state`, `intent`, `area_source`, `confidence`, `rate_source`, `layer`, `method`, `feature`;
  - custom metric: `results_count`;
  - two explorations to create: "Data block → lead" (`view_public_data` → `generate_lead` funnel by `content_group`) and "Report → share → view" for brokers.
- **Backoffice host:** no GA events. Staff actions go to the audit log only.

**e) Analytics tests.**
- Unit tests in `analytics.test.ts` for the new types and for the params mapping.
- e2e (`apps/web/e2e/public-site.spec.ts` and a new `public-data.spec.ts`) asserting the dataLayer receives:
  - `page_view` with the right `content_group` on each new route;
  - `view_public_data` once per block;
  - `generate_lead` with `lead_type` and `intent` on each new form;
  - `simulate_financing` and `edit_rate` with `rate_source`;
  - `share` from the report builder.
- A test that fails if any event param contains an email, a phone pattern, a CPF/CNPJ pattern or an IPTU SQL pattern.

## 6. Tests and quality (in addition to §5e)
- Readers: header assertions, encodings, personal columns dropped (fixtures), idempotent re-ingest, rejects with reasons.
- Aggregates: typical area rounding, unit-area list threshold (≥ 3 units), stage mapping, current-rate deltas and the late flag, census → neighborhood aggregation, distance and minutes.
- Pages: every state in the states-components boards (Playwright screenshots at 390 and 1440); the noindex rules; sitemaps; SourceLine present on every block; no public payload containing SQL, process number, CNPJ or unit-level values (API contract tests).
- Broker: the report token expires; the view count; the AI draft is rejected when it contains numbers not in the report; the plan lock.
- Backoffice: role permissions, audit entries, CSV of rejects.
- Accessibility: map layers usable by keyboard and listed as text; the chart has a table alternative; direction is never shown by color alone.

## 7. How to work
1. **Plan first, and wait for my "go".** The plan covers:
   - what you found for each source in §0 (URLs, formats, counts, licenses, series codes);
   - migrations;
   - whether SEO-2's IPTU ingestion exists;
   - the census → neighborhood rule;
   - for Vila Mariana and the whole city, how many building, street, /obras and /bairros pages change or become indexable;
   - the GA4 event list as you will implement it;
   - anything that conflicts with CLAUDE.md or earlier SEO prompts.
2. Then build in this order, one commit per phase on branch `feat/public-data`; do not push:
   - PD-A: sources registry + backoffice Dados públicos + analytics plumbing (`content_group`, `view_public_data`, GTM file).
   - PD-B: IPTU.
   - PD-C: permits + Incorporadoras.
   - PD-D: Banco Central.
   - PD-E: GeoSampa/IBGE guide + NearbyBlock + filter.
   - PD-F: Relatório de mercado.
3. Rebuild the UI from `packages/ui` and the tokens; the mockups' inline styles are references only.
4. At the end:
   - update docs/analytics.md, docs/data-sources/public-data.md and docs/mockups/public-data/README.md (anything that deviates from the mockups goes in `docs/mockups/DEVIATIONS.md`);
   - list what I must do by hand: GTM import (Merge), GA4 key events and dimensions, licenses to confirm, editorial texts to write, the plan entitlement decision.
```
