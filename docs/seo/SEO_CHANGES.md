# SEO indexing fixes (branch `seo/indexing-fixes`, 27/11/2026)

Response to the Search Console state of 27/11/2026: 13.484 URLs in the sitemaps, 603 indexed. Production numbers below come from read-only queries on the production database on 27/11/2026. Nothing is deployed.

## Read this before deploying

1. **The ITBI page is already indexed in production.** `ITBI_SP_RULES_REVIEWED` is on there (the page serves `index, follow`). The new legal copy (Task 7) goes live and indexed as soon as this deploys, so review it first.
2. **Set the 2026 ITBI limits** after checking them: `ITBI_SP_SFH_LIMIT_CENTS=12096800`, `ITBI_SP_SFH_PROPERTY_LIMIT_CENTS=72580800`, `ITBI_SP_EXEMPTION_LIMIT_CENTS=24552777`. While they are unset, the calculator applies 0,5% to the whole financed part with no property-value limit, and the copy uses generic wording.
3. **The duplicate merge happens on the next ITBI refresh, not on deploy.** Run a refresh after deploying, then run `uv run python -m app.scripts.slug_redirect_report > slug-redirects.csv` for the full redirect CSV.

## Commits

| Commit | Task |
|---|---|
| `eb89058` feat(seo): index /imoveis/ pages from one live listing… | 1 |
| `28e5af6` fix(market): one street and one building per address… | 2 |
| `63f8e5a` feat(seo): page-quality score decides which condo and street pages… | 3 |
| `ff6241e` feat(seo): data-driven condo and street pages… | 4 and 5 (same files) |
| `eb753e6` fix(seo): no Product schema; ApartmentComplex… | 6 |
| `2255a2b` feat(seo): ITBI calculator page… | 7 |
| `fdd62d4` fix(seo): www.casvitta.com.br 301s to the apex | 8 |
| (this file) | docs |

## Task 1: `/imoveis/` noindex

**What I found:** the noindex was deliberate. A listing page was indexable only with ≥ 3 live listings in a gated neighborhood. Production has no live marketplace listings, so all ~500 excluded pages are the empty "Ainda não há apartamentos…" state.

**Decision (agreed before starting):** index from **1** live listing. Empty pages stay `noindex, follow`, because an indexed empty results page reads as a soft 404 and would hurt a new domain.

- [imoveis/…/[bairro]/page.tsx](../../apps/web/src/app/(marketplace)/imoveis/[transacao]/[cidade]/[bairro]/page.tsx), [imoveis/…/[rua]/page.tsx](../../apps/web/src/app/(marketplace)/imoveis/[transacao]/[cidade]/[bairro]/[rua]/page.tsx), [listings.ts](../../apps/web/src/lib/data/listings.ts):
  - `MIN_LISTINGS_INDEXABLE = 1`
  - robots now depend only on listings
  - self canonical (already in place)
  - merged or renamed streets and neighborhoods now 301 to the listings at their current slug (they used to 404)
- `imoveis` child sitemap ([service.py](../../apps/api/app/domains/market_data/service.py) `_listing_page_entries`): lists every neighborhood and street listing page with ≥ 1 live listing, `lastmod` = newest listing. It was always empty before.
- robots.txt does not block `/imoveis/`.
- **Verification on the live site (before deploy):** all 3 sample URLs return 200 with `noindex, follow` and a self canonical, and no `X-Robots-Tag` header. After deploy they stay noindex until each has a live listing. That is the intended behavior.
- The city hub `/imoveis/{venda|aluguel}/sao-paulo` stays `noindex, follow`.

## Task 2: duplicate entities

**Root cause:** the ITBI source spells one street several ways (`AV S LUIS` / `AV SAO LUIS`, `R DR` / `R DOUTOR`, `R CONS` / `R CONSELHEIRO`, `AV BEM TE VI` / `AV BEM-TE-VI`). Street and building keys used the raw spelling, so each spelling became its own street (`avenida-sao-luis-2`) and building (`edificio-copan-2`). **All six examples in the brief are this case.**

**Fix, in the import step** ([normalize.py](../../apps/api/app/domains/market_data/normalize.py), [places.py](../../apps/api/app/domains/market_data/places.py)). A one-off data fix would have been undone by the next refresh, so:
- Keys use the street's identity (the slug of its display name).
- On the next refresh, stored duplicates merge into the record without a suffix. Old slugs go into `market_slug_redirects` and become a single 308 permanent redirect (Next's `permanentRedirect`, which Google treats like a 301).
- A **named condominium under several street numbers of the same fiscal block, with the same construction year**, becomes one building. Examples: Copan on Av. Ipiranga 200 and Av. São Luís 200; Louvre at Av. São Luís 166–214. This is a judgment call; please review it in the CSV.
- Different buildings that share a name keep their record. A bare `-2` becomes a descriptive slug (`edificio-copan-rua-augusta-10`) and redirects.
- Sitemaps only list current slugs, so the duplicates leave the sitemap automatically.

**Production estimates** (exact numbers come from the report script after the refresh):

| | Count |
|---|---|
| Street duplicates merged (spelling) | ~1.569 of 39.267 streets |
| Building duplicates merged (spelling) | ~1.652 of 29.912 buildings |
| Building merges, one condo under several numbers | ~901 (809 condos) |
| Name groups left (different buildings) | ~958 groups; their `-N` slugs become descriptive |

**CSV:** [redirects-preview.csv](redirects-preview.csv) covers the brief's examples plus four streets, checked by hand against production. The full CSV comes from `app/scripts/slug_redirect_report.py` after the refresh.

**Likely cause of the 467 "Alternate page with proper canonical" (unverified):** these are probably not the `-2` pages, which have self canonicals. More likely:
- `?predio=` links from every condo page to the valuation tool, which canonicalize to the URL without the parameter;
- `www.` URLs.

Both are harmless; the second is now a 301 (Task 8).

## Task 3: sitemap prioritization

- [quality.py](../../apps/api/app/domains/market_data/quality.py) scores pages using only signals these pages actually have. There are no unit counts, photos or descriptions yet.

| Page | Signals (points) | Max |
|---|---|---|
| Condo | sales 40, prices shown 20, a sale in the last 24 months 15, a real building name 15, construction year 5 | 95 |
| Street | sales in 36 months 40, prices shown 20, buildings with their own page 25, a sale in the last 12 months 15 | 100 |

- Thresholds are settings: `MARKET_SITEMAP_MIN_BUILDING_SCORE=85`, `MARKET_SITEMAP_MIN_STREET_SCORE=80`.
- Pages below the threshold stay live and indexable; they just aren't submitted.
- I kept the existing child sitemap names rather than renaming sitemaps Google already knows. They are already split by type and carry `lastmod` = data refresh, or newest listing for `imoveis`.

**URLs per child sitemap** (production data, before the merge, which may raise condo scores a little):

| Child sitemap | Type | URLs |
|---|---|---|
| `/sitemaps/sao-paulo/condominios.xml` | condominio | ~904 (was ~10.437) |
| `/sitemaps/sao-paulo/ruas.xml` | rua | ~797 (was ~2.885) |
| `/sitemaps/sao-paulo/bairros.xml` | preco-m2 | 49 (48 neighborhoods + city index) |
| `/sitemaps/sao-paulo/financiamento.xml` | tools | 48 |
| `/sitemaps/sao-paulo/avaliacao.xml` | tools | 49 |
| `/sitemaps/sao-paulo/itbi.xml` | tools | 1 |
| `/sitemaps/sao-paulo/imoveis.xml` | imoveis | 0 today (grows with live listings) |
| `/sitemaps/paginas.xml` | static pages | unchanged |

Condo plus street pages come to about **1.700**, inside the 1.500–2.000 target.

## Task 4: condo and street content

**Audit:**
- Already handled: stats, comparison and the simulator were already hidden below the privacy gate.
- Generic on every page:
  - the one-line lead;
  - the "Anúncios" block (same empty state on ~30k pages);
  - for address-named buildings, the H1 and `<title>` repeated the address ("Edifício na Rua X, 477 · Rua X, 477").

**Changes:**
- A summary built from the page's own published numbers. It is the lead and the meta description: where the building is, year, sales and median (priced groups only), typical area, comparison with the neighborhood, recent sales. See [summaries.ts](../../apps/web/src/screens/market/summaries.ts).
- Title and H1 carry the full address:
  - "Edifício Copan, Avenida Ipiranga, 200 – Consolação, São Paulo"
  - address-named buildings lead with the address
  - the API now exposes `BuildingPage.named`
- The street title adds "São Paulo".
- The condo "Anúncios" block links to the street's `/imoveis/` venda and aluguel pages.

**Privacy, deliberately not done:** "recent sale or ITBI-declared values" per page. CLAUDE.md and the design rules allow prices only for groups of ≥ 10 sales, never a single sale, an exact date or a unit. Only gated aggregates appear.

**Not possible with current data:**
- metro stations;
- unit mix and floors (needs the IPTU register, SEO-2);
- photos.

## Task 5: internal linking

- Breadcrumbs (visible and `BreadcrumbList`) were already on every market page type. I checked condo, street, `/imoveis/`, price/m², ITBI, valuation and financing.
- Condo pages now link to up to **6 nearby condominiums** of the neighborhood (`BuildingPage.nearby_buildings`), on top of the same-street list, so a building alone on its street still links onward. They already linked to their street, the neighborhood price page, valuation, financing and ITBI.
- `/imoveis/` neighborhood hubs link to 8 top streets (was 3). Price/m² hubs already link to their top 10 streets and buildings.
- ITBI was already in the main navigation (three menu entries in [site-nav.ts](../../apps/web/src/lib/site-nav.ts)).
- **Not verified:** a full crawl-depth check ("within 4 clicks"). Expected path: home → menu → neighborhood hub → top street or building → nearby buildings. Run a crawler (e.g. Screaming Frog) on production after deploy to confirm.

## Task 6: structured data

**Where the merchant-listing errors came from:** [audience/shared.tsx](../../apps/web/src/screens/audience/shared.tsx) marked plans and owner packages as `Product` with `brand: {"@id": …}`. That explains the 7 invalid items and the invalid `brand`. They are now `Service` with an `Organization` provider, and a test asserts no `Product` is emitted.

| Page type | Schema now |
|---|---|
| Condo | `ApartmentComplex` with `PostalAddress` and `image` (the route's card), plus `BreadcrumbList` and `Dataset` |
| Street, neighborhood | `Place`, `BreadcrumbList`, `Dataset` (unchanged) |
| `/imoveis/` | `ItemList` with absolute URLs when there are listings (the URLs were relative before); each listing page keeps `RealEstateListing` |
| ITBI | `WebApplication` + `FAQPage` (FAQPage only while the rules are reviewed; on in production) |
| All | `BreadcrumbList` |

Kept: the `Offer` inside `RealEstateListing` (that's where schema.org puts a listing's price) and in `WebApplication` (free tool). Neither is a `Product`, and neither triggers merchant listings.

**Validation** (local render in mock mode, script checking JSON parse, required properties, absolute URLs, no `Product`):

| Page | Result |
|---|---|
| condo, named | OK |
| condo, address-named | OK |
| street | OK |
| `/imoveis/` hub | OK |
| price/m² | OK |
| ITBI | OK |
| valuation | OK |
| /precos | OK |
| /anunciar-imovel | OK |

**Not done:** `geo` on condos. Buildings have no coordinates yet.

## Task 7: ITBI page

- Title "Calculadora de ITBI São Paulo 2026 – Simule o valor do ITBI".
- Nine questions in search order: alíquota, como calcular, base, financiamento, isenção, quem paga, quando, atraso, guia.
- Worked examples computed by the calculator itself.
- An "Fontes oficiais" block.
- **Fixed errors:**
  - the payment deadline: it is before the deed is signed, or within 10 days of a private instrument, not "before registration";
  - the Prefeitura link was an old URL;
  - the calculator applied the SFH rate above the property-value limit.

**Verified against official sources on 27/11/2026:**

| Rule | Source |
|---|---|
| Rate 3% | Lei 11.154/1991 art. 10, II |
| SFH 0,5% on the financed part, 2026 cap R$ 120.968,00, property limit R$ 725.808,00 | art. 10, I; Prefeitura calculation page |
| Exemption up to R$ 245.527,77 (first acquisition or PMCMV, to live in) | Lei 13.402/2002; exemptions page |
| Buyer pays (assignor in an assignment) | art. 6 |
| Deadlines and late fine (0,33%/day up to 20% + Selic) | art. 12; deadlines page |
| Guia issued through the DTI, online only | Prefeitura ITBI page |

**Calculation base, stated with care:**
- The Prefeitura still uses the higher of the declared price and the VVR (FAQ Q25).
- STJ Tema 1113 (2022) says the base is the declared value and the city cannot impose VVR as a floor.
- The STF appeal (RE 1412419) is still pending.
- The page says the simulator calculates as the guia does.

**Could not verify; left out of the copy:**
- the annual update index for the limits;
- HMP;
- a "no other property" condition;
- PIX as a payment method;
- whether the 10-day rule names bank contracts.

Also check whether LC 227/2026 (new CTN art. 38) changes the base discussion.

## Task 8: technical checks (live site, 27/11/2026)

**robots.txt:**
- Disallows `/cadastro`, `/entrar`, `/leilao/confirmado`, `/favoritos`, `/minhas-visitas`, `/api/`, `/dev/`, `/app/`, the same for AI crawlers.
- Nothing important is blocked.
- The "Blocked by robots.txt: 1" URL is most likely `/entrar` or `/cadastro`, linked from the header. Intended. The GSC report shows the exact URL.

**Hosts:**
- `https://www.casvitta.com.br` answered **200** (with an apex canonical). It now 301s to the apex in one hop ([proxy.ts](../../apps/web/src/proxy.ts)).
- `http://` 301s to `https://` at the load balancer, with an explicit `:443` in the Location header.
- `http://www…` is therefore 2 hops (LB, then app). To make it one hop, add a host rule on the load balancer that sends `http://www` straight to `https://casvitta.com.br`.

**Status and redirects:**
- Sample pages return 200.
- Trailing slash gives a single 308.
- Merged slugs will give a single 308.

**Rendering:** server-side. On the Copan page the H1, summary and 29 internal links are in the raw HTML.

**Page weight and Core Web Vitals risks (condo template):**
- No images, so no image layout shift.
- Fonts come through next/font.
- Risks:
  - HTML 319 KB raw / 81 KB gzipped, mostly the RSC payload (the page data is serialized twice);
  - 16 script tags;
  - TTFB 1,7 s on an uncached hit.
- Worth a follow-up: trim the payload passed to client components (AlertForm, simulator) and check cache hit rates. Not changed here.

## Checks run

- `make check` passes: ruff, mypy, 478 pytest, prettier, eslint, tsc, 220 vitest across packages.
- Tests ran against a separate local test database (`casvitta_test_seo`). The shared `casvitta_test` currently fails setup: it has a `bank_listings` table from the Caixa research work that blocks dropping `market_buildings`.
- **Not run:** Playwright e2e (needs a production build). I checked that the existing assertions still match the changed copy.

## After deploy

1. Run an ITBI refresh, then the redirect report (see the top of this file).
2. Resubmit `https://casvitta.com.br/sitemap.xml` in Search Console.
3. Page indexing → "Excluded by 'noindex' tag" → **Validate fix** only once listing pages have listings. Until then they are excluded on purpose.
4. Request indexing for the URLs in [recrawl-urls.txt](recrawl-urls.txt).
