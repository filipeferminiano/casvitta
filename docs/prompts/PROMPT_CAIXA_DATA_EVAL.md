# PROMPT — Evaluate Caixa's public property-sale data (leilão / licitação / venda online / venda direta)

> For Claude Code, run in the Casvitta monorepo (`apps/api` = FastAPI + SQLAlchemy + Alembic + Postgres, `apps/web` = Next.js).
> This is a **research and evaluation task, not a build.** Do not add migrations, routes or UI. Write code only under `research/caixa/` and the report under `docs/research/`.

## 1. Context

Casvitta wants to show auction and bank-owned properties next to its regular listings, starting with **Caixa Econômica Federal**. Caixa is the lowest-risk source because:
- it sells its own repossessed properties, so its lists carry no debtor personal data; and
- it publishes the lists itself on the "Imóveis CAIXA" portal (`https://venda-imoveis.caixa.gov.br`), including downloadable files under `/listaweb/`.

Caixa also accredits real-estate brokers to intermediate online and direct sales (`/listaweb/lista_corretores.zip`). Those brokers are a possible lead/commission channel for Casvitta's CRM users.

Casvitta's edge over existing auction aggregators is its **paid-price data**: the ITBI pipeline in `apps/api/app/domains/market_data/`, which covers `ingest`, `clean`, `locate`, `aggregate`, `valuation` and `gates`. The key question this task answers is whether the Caixa data is good enough to put the Caixa price next to a Casvitta paid-price estimate, with honest confidence.

Read `CLAUDE.md` and `apps/api/app/domains/market_data/` (especially `valuation.py`, `locate.py`, `gates.py`) before starting.

## 2. Guardrails (non-negotiable)

- **Be polite to Caixa's servers.**
  - Read and respect `robots.txt` and the portal's terms before fetching anything; quote the relevant lines in the report.
  - Send a descriptive User-Agent that names Casvitta and gives a contact email placeholder.
  - Allow at most 1 request every 2 seconds and no parallel requests.
  - Cache every raw response on disk and never re-fetch what is cached.
- **List files first.** Prefer the official downloadable lists. Fetch individual property detail pages only for a **sample of at most 200 properties**, to learn which fields exist there and not in the lists.
- **No personal data.** If any field contains a person's name, CPF or similar, drop it at ingestion and report that it existed. Never write it to disk outside the raw cache, and exclude the raw cache from git.
- **No photos.** Record whether a photo URL exists; do not download images.
- **Git.** Do not commit raw data. Add `research/caixa/raw/` and `research/caixa/cache/` to `.gitignore`. Work on a new branch `research/caixa-data`. Do not push; leave commits to Filipe.
- If the portal blocks automated access (captcha, 403, terms that forbid it), **stop and report**. Do not work around blocks.

## 3. Pre-registered questions and go / no-go criteria

Write these into the report **before** looking at results, then answer each with numbers.

| # | Question | Go if |
|---|---|---|
| Q1 | Can we download complete lists for all 27 UFs automatically? | Yes, from official files, no scraping of search pages needed |
| Q2 | How many properties are there, by UF, city, type and sale modality? | ≥ 1.000 properties in SP state |
| Q3 | Which fields exist? Coverage % per field (address, neighborhood, area, rooms, appraisal value, sale price, discount, modality, financing accepted, FGTS accepted, occupancy, auction dates, detail link) | Address + area + price + modality ≥ 90% |
| Q4 | Can we geocode / match them to our places? Match rate against `market_data` neighborhoods / streets for the city of São Paulo | ≥ 70% matched to a neighborhood in São Paulo city |
| Q5 | For matched SP properties, how does Caixa's price compare with our ITBI paid-price estimate (`valuation.py`)? Distribution of (Caixa price ÷ Casvitta estimate) | Estimate available with "confiança média" or better for ≥ 50% of matched |
| Q6 | How fresh is it? Daily churn: new, removed and price-changed properties over consecutive downloads | Lists change daily and we can detect diffs by a stable ID |
| Q7 | Is there a stable property ID usable as our foreign key? | Yes |
| Q8 | Accredited brokers list: fields, count in SP, and whether we can match them to CRECI numbers | CRECI present for ≥ 90% |

Kill criteria: Q1, Q3 or Q7 fail → stop; recommend a partnership or licensed feed instead.

## 4. Steps

1. **Discover.**
   - Map the portal: list pages, downloadable files and their URL patterns, encodings and update timestamps.
   - Check `robots.txt` and the terms.
   - Write the findings to `research/caixa/SOURCES.md`.
2. **Download.**
   - Write `research/caixa/fetch.py`, a small CLI with `--uf SP` and `--all`, that saves raw files with the date in the filename.
   - Expect Latin-1 or Windows-1252 encoding, `;` separators, preamble lines before the header and Brazilian number formats. Handle them explicitly and document them.
3. **Parse and profile.**
   - Write `research/caixa/parse.py`, which normalizes into one typed table: pandas or polars, then parquet in `research/caixa/out/`.
   - Profile every column: type, null %, distinct values, examples, outliers.
   - Normalize modality names, property types, money and percentages.
   - Flag rows where `price > appraisal` or the discount is inconsistent with the two values.
4. **Detail sample.**
   - Fetch at most 200 detail pages, stratified by modality and type.
   - List the extra fields they contain: matrícula, occupancy, debts of condomínio and IPTU and who pays them, financing rules, edital link.
5. **Match to Casvitta places.**
   - For São Paulo city, reuse the normalization and location logic in `market_data` (`normalize.py`, `locate.py`, `places.py`). Import the functions; do not copy them.
   - Report the match rate by level (street, neighborhood) and the reasons for failures.
6. **Price comparison.**
   - For matched properties with an area, call the valuation logic the same way the "Quanto vale" tool does.
   - Output the distribution of Caixa price ÷ estimate, by modality and type, with sample sizes.
   - Respect the publication gates in `gates.py`: never conclude from groups below the minimum sample.
7. **Freshness.**
   - Run the SP download on at least 3 different days, if the session allows. Otherwise document how to run it and simulate with whatever historical files the portal exposes.
   - Report the churn per day by stable ID.
8. **Brokers list.** Parse `lista_corretores`, count it by UF and city, and check the CRECI format.

## 5. Deliverables

- `docs/research/CAIXA_DATA_EVALUATION.md`, in English. Keep it short and lead with the numbers:
  - One-paragraph verdict: go / no-go per question, overall recommendation.
  - Source map, legal and robots notes with quotes.
  - Field dictionary: Caixa field → proposed Casvitta field, coverage %, example.
  - Volume tables (UF, SP cities, type, modality).
  - Match and price-comparison results with charts saved as PNG in `docs/research/img/`.
  - Data-quality issues found.
  - A proposed ingestion design, **not implemented**:
    - daily job;
    - staging table → normalized `auction_listings` table;
    - stable-ID diffing;
    - how it plugs into `market_data` valuation;
    - what is shown publicly versus kept internal.
  - Draft SQLAlchemy model and Alembic migration as code blocks in the report only. Do not add files to `migrations/`.
  - Open questions for Filipe, in particular:
    - how to label Caixa listings, given the rule that every listing shows CRECI;
    - whether to show the broker-accreditation channel;
    - whether to cover other banks next.
- `research/caixa/` scripts that reproduce everything with one command: `make -C research/caixa all` or `uv run`.
- A summary in the final message: verdict, 5 key numbers and the top 3 risks.

## 6. Product rules to respect in the recommendations

- UI copy is in pt-BR; code and docs are in English.
- Never present the Caixa price as a "deal" without the paid-price comparison and its sample size. The wording is "estimativa, não é laudo" and "não é recomendação".
- Missing data shows as "Não informado"; never infer occupancy, debts or financing.
- Casvitta never conducts auctions or receives payments. It links to Caixa or the official auctioneer, or routes the lead to an accredited broker.
