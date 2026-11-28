# Caixa sale lists: data evaluation

Research only, not a build. Data downloaded 27/11/2026 (lists generated 26/11/2026). Reproduce with `make -C research/caixa all` (needs the local ITBI database). Sources, formats and access rules: [research/caixa/SOURCES.md](../../research/caixa/SOURCES.md).

## Verdict

**Go for ingestion, with two conditions before anything is public.** Caixa publishes complete, daily, machine-readable lists for all 27 UFs, under stable IDs and with no personal data. In São Paulo city, 93% of properties match a Casvitta neighborhood, and 67% of matched properties get an ITBI estimate at "confiança média" or better. Seven of the eight criteria pass. Q6 (daily churn) is pending, because only one live download exists.

Conditions:
1. **Legal reading of Caixa's terms.** The terms say that site content "pertence à CAIXA" and that "uso não autorizado" can be penalized. Showing listings needs that reading or a written OK from Caixa.
2. **Leilão SFI needs the detail page.** For "Leilão SFI" (66% of São Paulo's list) the list price is the **1st-auction minimum**. The 2nd-auction minimum, a median 20% lower, appears only on the detail page. Comparing the list price alone makes these properties look ~18% *above* paid prices.

For "Licitação Aberta" and "Venda Direta Online" the list price is the real asking price: a median 0.71× and 0.68× the paid-price estimate, and 70–80% of them sit below the estimate's range.

| # | Question | Go if | Result | |
|---|---|---|---|---|
| Q1 | Complete lists for all 27 UFs, automatically? | Official files, no search-page scraping | 27 UF files + `geral`, all HTTP 200 with no block; `geral` = union of the UF files (21.106 = 21.106) | **Go** |
| Q2 | Volume by UF, city, type, modality | ≥ 1.000 in SP state | **3.488** in SP state (21.106 in Brazil; 794 in São Paulo city) | **Go** |
| Q3 | Fields and coverage | Address + area + price + modality ≥ 90 % | **91,5 %** in SP, 93,2 % in Brazil. FGTS, auction dates and the 2nd-auction price are only on detail pages; occupancy is nowhere | **Go** |
| Q4 | Match to our places, São Paulo city | ≥ 70 % to a neighborhood | **92,6 %** (Bairro text alone: 76,1 %; street level or better: 77,2 %) | **Go** |
| Q5 | Caixa price vs ITBI estimate | Estimate "média" or better for ≥ 50 % of matched | **67,1 %** (493 of 735) | **Go** |
| Q6 | Freshness, daily churn by stable ID | Lists change daily, diffs by stable ID | Regenerated daily (`Last-Modified` ~22h00 in São Paulo). Daily churn **not measured yet**, one day only. Over 7 months 94 % of SP IDs changed | **Pending** |
| Q7 | Stable ID usable as a foreign key | Yes | `N° do imóvel`: unique (0 duplicates in 21.106), unchanged on all 214 properties present in both April and November, and the detail URL key (`hdnimovel`) | **Go** |
| Q8 | Accredited broker list: fields, SP count, CRECI | CRECI present ≥ 90 % | 1.975 accredited **agencies** (all "Pessoa Jurídica"), **535** in SP; CRECI present and numeric for **100 %** | **Go** |

Kill criteria (Q1, Q3, Q7) all pass.

The questions and thresholds above come verbatim from the task brief, which set them before any data was downloaded. None was changed after seeing results.

## Source, legal and robots

- Lists: `https://venda-imoveis.caixa.gov.br/listaweb/Lista_imoveis_{UF}.csv` (UF ∈ `geral`, `AC`…`TO`), linked from `/sistema/download-lista.asp`. Brokers: `/listaweb/lista_corretores.zip`. Details: `/sistema/detalhe-imovel.asp?hdnimovel={id}`.
- `venda-imoveis.caixa.gov.br/robots.txt` returns 404, so there are no restrictions. `www.caixa.gov.br/robots.txt` disallows only SharePoint paths: `Disallow: /_layouts/`, `/_vti_bin/`, `/_catalogs/`, `/*/DispForm.aspx`, `/*/EditForm.aspx`, `/*/NewForm.aspx`.
- Terms of use (`/termos-de-uso/`, last updated 13/09/2016): *"Todas as informações constantes do site e serviços por ele relacionados, como textos, imagens, marcas, entre outros, pertencem à CAIXA e são protegidas por lei, a menos que esteja indicado expressamente o contrário. O uso não autorizado poderá gerar penalidades previstas em lei."* Nothing on automated access; nothing that licenses reuse.
- Access behavior: a `302` + `Set-Cookie: security=true` cookie check, which any client with a cookie jar passes. No captcha, 403 or 429 in ~255 requests.
- Our client sent one request at a time, at least 2 s apart, with User-Agent `CasvittaResearchBot/0.1 (… contact: dados@casvitta.com.br [placeholder])`. Everything is cached; the lists are fetched once per day.
- **Personal data.** The property lists hold none: 0 CPF/CNPJ patterns or personal keywords in 21.106 rows. Two places do:
  - The broker file holds `Nome`, `CPF/CNPJ`, `E-Mail`, `Telefone 1/2` and an address. All are dropped at parse.
  - 106 of the 200 detail pages name the auctioneer (`Leiloeiro(a)`). The name is dropped at parse.
- No photos downloaded: 199 of 200 detail pages link at least one photo.

## Field dictionary

Coverage: list fields over 21.106 rows nationally and 3.488 in SP state; detail fields over 200 detail pages (all modalities).

| Caixa field | Where | Proposed Casvitta field | Coverage | Example |
|---|---|---|---|---|
| `N° do imóvel` | list | `external_id` (text; up to 13 digits) | 100 % | `8555539791353` |
| `UF`, `Cidade` | list | `state`, `city_name` → `market_cities` | 100 % | `SP`, `SAO PAULO` |
| `Bairro` | list | `neighborhood_raw` → `neighborhood_id` | 100 % (free text, often the district) | `GUAIANAZES` |
| `Endereço` | list | `address_raw`, `street_raw`, `street_number`, `street_id` | 100 %; number 76,6 % (95,3 % SP), rest `N. S/N` | `RUA X, N. 670, LT 09 QD O` |
| `Preço` | list | `list_price_cents` (see Leilão SFI) | 100 % | `136.584,86` |
| `Valor de avaliação` | list | `appraisal_cents` | 100 % | `217.000,00` |
| `Desconto` | list | `discount_pct` (recompute; floored at 0 by Caixa) | 100 % | `37.06` |
| `Financiamento` | list | `financing_accepted` | 100 % (6,4 % "Sim") | `Sim` |
| `Descrição` → type | list | `property_type` | 100 % | `Apartamento` |
| `Descrição` → área total | list | `area_total_m2` | 75,2 % (85,7 % SP) | `55.18` |
| `Descrição` → área privativa | list | `area_private_m2` | 94,8 % | `48.79` |
| `Descrição` → área do terreno | list | `area_land_m2` | 40,7 % | `224.29` |
| `Descrição` → qto(s), vaga(s) | list | `bedrooms`, `parking` | 84,9 %, 49,8 % | `2 qto(s)` |
| `Modalidade de venda` | list | `modality` (enum) | 100 % | `Licitação Aberta` |
| `Link de acesso` | list | `detail_url` | 100 % | `…?hdnimovel=…` |
| Valor mínimo 1º / 2º Leilão | detail | `min_price_1st_cents`, `min_price_2nd_cents` | 100 % of Leilão SFI pages | |
| Data do 1º/2º Leilão, da Licitação | detail | `event_starts_at[]` | 100 % of auction / licitação pages | `06/01/2027 - 10h00` |
| Edital (+ item, PDF) | detail | `edital_ref`, `edital_url` | 100 % of auction / licitação pages | `EL00600226CPARE.PDF` |
| Formas de pagamento | detail | `accepts_fgts`, `accepts_financing`, `cash_only` | 100 % have the text: FGTS 22 %, SBPE financing 25 %, cash only 54 % | `Recursos próprios. Permite utilização de FGTS.` |
| Condomínio / Tributos rule | detail | `condo_debt_rule`, `tax_debt_rule` (rule only, **no amounts**) | 100 % | `Sob responsabilidade do comprador, até o limite de 10% …` |
| Matrícula, Comarca, Ofício | detail | `registry_number`, `registry_district`, `registry_office` | 100 % | `194`, `ANAJAS-PA`, `01` |
| Inscrição imobiliária | detail | `municipal_registration` (IPTU SQL in São Paulo) | 100 % | |
| Averbação dos leilões negativos | detail | `failed_auctions_registered` | 100 % | `Averbado` |
| CEP | detail | `cep` | 100 % | `05408-002` |
| Occupancy | — | `occupancy` = always "Não informado" | **0 %** (mentioned in free text on 1 % of pages) | |
| Photos | detail | `photo_count` only | 99,5 % | |

## Volumes

By UF: RJ 7.601 · **SP 3.488** · GO 3.062 · RS 1.283 · MG 988 · BA 666 · PE 545 · PR 432 · PB 375 · CE 348 · RN 293 · PI 285 · SE 272 · PA 265 · SC 225 · MS 220 · MT 172 · MA 145 · AM 109 · AL 107 · DF 93 · ES 50 · RO 33 · TO 28 · AC 17 · AP 2 · RR 2.

![Properties by UF](img/caixa_by_uf.png)

| SP state, top cities (246 cities) | n |
|---|---|
| São Paulo | 794 |
| Ribeirão Preto | 319 |
| Bauru | 150 |
| São José do Rio Preto | 121 |
| Piracicaba | 119 |
| Sorocaba | 99 |
| Araraquara | 95 |
| Praia Grande | 78 |
| Campinas | 68 |
| Cotia | 58 |

| Type | Brazil | SP state |
|---|---|---|
| Apartamento | 12.208 | 2.316 |
| Casa (+ Sobrado) | 7.490 | 942 |
| Terreno, Gleba | 1.085 | 185 |
| Prédio, Comercial, Loja, Sala, Galpão, Rural, Outros | 323 | 45 |

| Modality | Brazil | SP state | Price the list shows |
|---|---|---|---|
| Venda Direta Online | 9.926 | 401 | Asking price |
| Leilão SFI - Edital Único | 8.040 | 2.307 | **1st-auction minimum** (50 of 56 detail pages) |
| Licitação Aberta | 2.943 | 760 | Minimum bid |
| Venda Online | 197 | 20 | Minimum price |

## Matching to Casvitta places (São Paulo city)

Matching reuses `market_data` directly:
- `locate.NeighborhoodResolver` and `canonical_neighborhood` over the aliases stored on `market_neighborhoods`;
- `normalize.street_display_name` and `street_slug` for streets;
- ITBI `market_buildings` for street + number.

The levels are tried in order:

![Match levels](img/caixa_sp_match_levels.png)

| Level | n | % |
|---|---|---|
| Building (street slug + number among ITBI buildings, single neighborhood) | 446 | 56 |
| Bairro resolved + street in that neighborhood | 126 | 16 |
| Street exists in exactly one neighborhood | 41 | 5 |
| Bairro resolved, street not found | 122 | 15 |
| Not matched | 59 | 7 |

Why the 59 failed: the Bairro is unknown and either the street is unknown (38) or it exists in several neighborhoods (21). Typical Bairro values that failed are registry subdistricts (`44 SUBD LIMAO`, `31º SUBD PIRITUBA`, `13 SUBDISTRITO BUTAN`) and small developments (`JARDIM PEREIRA LEITE`, 12).

For 190 of the 356 building matches whose Bairro also resolved, the building lies in a different Casvitta neighborhood than the Bairro names. Caixa's `Bairro` is often the district (Guaianazes, Lapa de Baixo, Parque Colonial). Casvitta's neighborhood comes from the ITBI CEP vote, and that is the neighborhood "Quanto vale" uses for the same address. The building level is kept because it is the more specific signal. The adjacency table has only 18 pairs, so "adjacent" could not be tested. The price ratio barely moves by level (median 1,03 building vs 1,06 Bairro only).

**Area basis.** ITBI's built area is the IPTU area *with* common areas. For 377 apartments in buildings with ≥ 3 ITBI sales, the ITBI median area ÷ Caixa area is:

| Caixa area | p25 | p50 | p75 |
|---|---|---|---|
| Área total | 0,80 | 0,94 | 1,01 |
| Área privativa | 1,27 | 1,36 | 1,68 |

So apartments are valued on área total, falling back to área privativa only when total is missing. Using privativa would understate the estimate by ~27 %. Houses use the larger of the two.

## Price comparison

São Paulo city properties were valued by calling `tools.valuation` with `ValuationIn`, the same function "Quanto vale meu imóvel" uses. ITBI window to 31/08/2026, 24 months, kinds apartment and house.

| Valuation outcome (794) | n |
|---|---|
| Estimate, confiança alta | 61 |
| Estimate, confiança média | 432 |
| Estimate, confiança baixa | 26 |
| Outside coverage (no comparable group with ≥ 10 sales) | 193 |
| Not matched | 59 |
| Type not in ITBI (land, commercial) | 15 |
| No trusted area | 8 |

Distribution of **Caixa list price ÷ Casvitta estimate** (center), confidence média or alta only. Groups below 10 properties show their count only, the same gate `gates.py` uses (`market_min_price_group`).

| Group | n | p25 | median | p75 | Price below estimate's low end | Appraisal ÷ estimate (median) |
|---|---|---|---|---|---|---|
| All | 493 | 0,79 | 1,05 | 1,29 | 29 % | 1,13 |
| Leilão SFI · apartment | 343 | 0,99 | 1,18 | 1,34 | 10 % | 1,12 |
| Leilão SFI · house | 11 | 0,92 | 1,13 | 1,33 | 18 % | 1,15 |
| Licitação Aberta · apartment | 98 | 0,61 | 0,71 | 0,79 | 81 % | 1,16 |
| Venda Direta Online · apartment | 28 | 0,57 | 0,67 | 0,89 | 75 % | 1,12 |
| Licitação Aberta · house | 5 | — | — | — | — | — |
| Venda Direta Online · house | 5 | — | — | — | — | — |
| Venda Online (all) | 3 | — | — | — | — | — |

![Ratio distribution](img/caixa_sp_price_ratio_hist.png)

![Ratio by modality](img/caixa_sp_price_ratio_by_modality.png)

How to read this:
- **Caixa's appraisal runs ~13 % above what buyers paid in the same place and size band**, across every modality. The "desconto" Caixa shows is measured from that appraisal, so it overstates the gap to market prices.
- **Leilão SFI: the list price is the 1st-auction minimum**, often the outstanding debt and sometimes above the appraisal (3.922 rows nationally). In the detail sample the 2nd-auction minimum is a median 0,80× the first and 0,95× the appraisal. Applying that median factor puts the SFI 2nd auction at roughly 0,94× the estimate. That is an inference from 56 pages, not a measured SP number; measuring it needs the detail page of every SFI property, so the proposed design fetches it.
- **Licitação Aberta and Venda Direta Online are the honest "abaixo das vendas registradas" cases**: medians 0,71 and 0,67, three quarters below the estimate's low end. They exclude occupancy, debts and repairs, which Caixa does not inform. The UI must say so.

## Freshness

- Daily regeneration: every file's `Last-Modified` is between 01:00:01 and 01:00:56 UTC (22h00 in São Paulo), and the preamble's "Data de geração" is the previous day.
- **Daily churn: not measured.** The session covered one day. Running `make -C research/caixa daily` on consecutive days answers it (`analyze.py` reports new, removed, price-changed and modality-changed by ID).
- **Seven-month diff** (Internet Archive SP capture of 24/04/2026 vs 26/11/2026):

| Measure | Value |
|---|---|
| SP properties, April → November | 3.448 → 3.488 |
| IDs present on both dates | 214 (6 %) |
| New | 3.274 |
| Removed | 3.234 |
| Survivors with a price change | 210 of 214 (96 % down; median −16 %, p25 −40 %) |
| Survivors with a modality change | 130; most commonly Leilão SFI → Venda Direta Online (89) |
| Survivors with an address change | 10 (text edits) |
| Survivors with a changed detail URL | 0 |

Inventory turns over almost completely within months, and unsold auction properties come back as direct sales at lower prices. Daily diffing and price history are therefore core features, not extras.

## Accredited brokers (`lista_corretores.zip`)

- 1.975 rows, **all agencies** (`Tipo Pessoa = Jurídica`, CRECI-J), not individual brokers.
- By CRECI UF: SP 535, MG 214, RJ 184, PR 162, RS 130. In SP state: São Paulo city 157, Ribeirão Preto 18, Campinas 16, Guarulhos 15.
- Services: "Intermediação e Assessoramento" 1.969, "Intermediação" 6.
- Caixa's "Nota" rating, 1–4 stars: 1★ 1.122, 2★ 324, 3★ 300, 4★ 224.
- CRECI is present and digits-only in 100 % of rows (1–5 digits, no "-J" suffix, UF in a separate column, 100 % valid UF).
- Matching to Casvitta is possible on (UF, number) for **agency** workspaces only. Our `broker_profiles` hold individual CRECI-F numbers, and there is no automated CRECI lookup yet. The local database has 16 profiles, so no meaningful match rate exists yet.

## Data-quality issues

- **The list price means different things by modality** (see Price comparison). The list doesn't carry the 2nd-auction price.
- **Price > appraisal**: 3.926 rows, of which 3.922 are Leilão SFI. Caixa then shows "desconto 0", which accounts for all 3.851 rows where the shown discount disagrees with the two values; there is no other inconsistency.
- **Implausible area.** 413 apartments have total ÷ privativa below 1 or above 2,5 (national median 1,39). Example: 939,97 m² total vs 113,84 m² privativa. They are flagged and left unvalued.
- **`0.00` means "not informed"** in every area field. Área total is missing for 24,8 %.
- **Number missing ("S/N")** on 4.933 rows, mostly land and rural properties.
- **`Bairro` is noisy**: districts, registry subdistricts ("31º SUBD PIRITUBA"), developments, and `1` in the April file.
- **Bedrooms** missing for 1.139 apartments (9 %); the detail page lists "Quartos" on only 34 % of pages.
- **No occupancy field anywhere.** No debt amounts, only rules (Caixa pays condomínio above 10 % of the appraisal on 72 % of pages; the buyer pays everything on the rest).
- **Free-text address** mixes lot/block, unit, building and neighborhood ("Apto 03, BL 4", "LT 05 QD 16"). Unit parsing would be needed for building-level matches beyond street + number.

## Proposed ingestion design (not implemented)

**Domain** `app/domains/bank_listings/`, with a port `integrations/caixa` holding a fake adapter (fixture CSV + detail HTML) and the real adapter built from `polite.py`'s rules. It is platform-level data like `interest_signups`, not per workspace.

**Daily job** (arq, 07h00 America/Sao_Paulo, after the ~22h00 regeneration):
1. Download `Lista_imoveis_geral.csv`: one request, 7,7 MB. Store the file in object storage with its `Last-Modified`, plus one `bank_list_snapshots` row.
2. Parse into `bank_list_rows` (staging: one row per snapshot × ID, raw text kept, PII scan on free text).
3. Upsert `bank_listings` by `(source, external_id)`. Diff against the previous snapshot and write `bank_listing_events`: `listed`, `price_changed`, `modality_changed`, `delisted`, `relisted`.
4. Detail fetch, at most one request every 2 s, capped per run (e.g. 600 ≈ 20 min): new IDs and modality changes, in covered cities first. Parse the 2nd-auction price, dates, edital, payment forms, debt rules, CEP, inscrição. Drop `Leiloeiro(a)`.
5. Locate: `municipal_registration` (IPTU SQL) → ITBI building when the ITBI raw layer keeps the SQL. Otherwise street + number → building, then Bairro → neighborhood, then a unique street (the same functions this study used).
6. Value: call the valuation core (`comparable_groups` + `estimate`) with área total for apartments. Store the estimate on the listing with `window_end`. Recompute when an ITBI release lands.
7. Stop and alert on 403, 429, captcha, a changed header or a ±30 % row-count jump.

**What is public, what stays internal**

| Public (pt-BR UI) | Internal |
|---|---|
| Caixa's own facts: modality, prices (1st and 2nd auction where they apply), appraisal, dates, accepted payment, debt rule, a link to the official Caixa page and edital ("Ver na CAIXA") | Match level, Bairro disagreement, raw free text, inscrição, matrícula numbers |
| Casvitta estimate **range** only when confidence is média/alta and the group passes the gate. Copy: "Estimativa Casvitta a partir de N vendas registradas · estimativa, não é laudo · não é recomendação" | Estimates with confiança baixa, below-gate groups, ratios per property |
| "Ocupação: Não informado", "Débitos: regra da CAIXA, valores não informados" | Price-history events (shown later as "preço reduzido em dd/MM/yyyy", once tested) |
| No "oportunidade", "abaixo do mercado" or discount badge unless the price is below the range's low end, and then the wording is "Abaixo das vendas registradas na região (N vendas)" | Photos: never stored; link out (or embed Caixa's URL only if legal allows) |

**Draft model** (in a future `app/domains/bank_listings/models.py`):

```python
class BankListingSource(StrEnum):
    CAIXA = "caixa"


class BankSaleModality(StrEnum):
    DIRECT_ONLINE = "direct_online"  # Venda Direta Online
    ONLINE = "online"  # Venda Online
    OPEN_BID = "open_bid"  # Licitação Aberta
    AUCTION_SFI = "auction_sfi"  # Leilão SFI - Edital Único


class BankListingStatus(StrEnum):
    ACTIVE = "active"
    DELISTED = "delisted"


class BankListing(UUIDPrimaryKey, Timestamps, Base):
    """A property a bank sells itself; platform-level (no workspace)."""

    __tablename__ = "bank_listings"
    __table_args__ = (UniqueConstraint("source", "external_id"),)

    source: Mapped[BankListingSource] = mapped_column(str_enum(BankListingSource, 16))
    external_id: Mapped[str] = mapped_column(String(20))
    status: Mapped[BankListingStatus] = mapped_column(str_enum(BankListingStatus, 16))
    modality: Mapped[BankSaleModality] = mapped_column(str_enum(BankSaleModality, 24))
    property_type: Mapped[str] = mapped_column(String(24))
    state: Mapped[str] = mapped_column(String(2))
    city_name: Mapped[str] = mapped_column(String(80))
    city_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("market_cities.id"))
    neighborhood_raw: Mapped[str | None] = mapped_column(String(120))
    address_raw: Mapped[str] = mapped_column(String(300))
    street_number: Mapped[int | None]
    cep: Mapped[str | None] = mapped_column(String(8))
    neighborhood_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("market_neighborhoods.id"))
    street_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("market_streets.id"))
    building_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("market_buildings.id"))
    match_level: Mapped[str | None] = mapped_column(String(16))
    list_price_cents: Mapped[int] = mapped_column(BigInteger)
    appraisal_cents: Mapped[int] = mapped_column(BigInteger)
    min_price_1st_cents: Mapped[int | None] = mapped_column(BigInteger)
    min_price_2nd_cents: Mapped[int | None] = mapped_column(BigInteger)
    area_total_m2: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    area_private_m2: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    area_land_m2: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    area_suspect: Mapped[bool] = mapped_column(default=False)
    bedrooms: Mapped[int | None] = mapped_column(SmallInteger)
    parking: Mapped[int | None] = mapped_column(SmallInteger)
    financing_accepted: Mapped[bool | None]
    accepts_fgts: Mapped[bool | None]  # None until the detail page is read
    cash_only: Mapped[bool | None]
    condo_debt_rule: Mapped[str | None] = mapped_column(Text)
    tax_debt_rule: Mapped[str | None] = mapped_column(Text)
    event_dates: Mapped[list[dict[str, str]]] = mapped_column(JSONType, default=list)
    edital_url: Mapped[str | None] = mapped_column(String(300))
    detail_url: Mapped[str] = mapped_column(String(300))
    detail_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    photo_count: Mapped[int | None] = mapped_column(SmallInteger)
    estimate_center_cents: Mapped[int | None] = mapped_column(BigInteger)
    estimate_low_cents: Mapped[int | None] = mapped_column(BigInteger)
    estimate_high_cents: Mapped[int | None] = mapped_column(BigInteger)
    estimate_confidence: Mapped[str | None] = mapped_column(String(8))
    estimate_comparables: Mapped[int | None]
    estimate_window_end: Mapped[date | None] = mapped_column(Date)
    first_seen_on: Mapped[date] = mapped_column(Date)
    last_seen_on: Mapped[date] = mapped_column(Date, index=True)


class BankListingEvent(UUIDPrimaryKey, Base):
    __tablename__ = "bank_listing_events"

    listing_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bank_listings.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(24))  # listed/price_changed/modality_changed/delisted/relisted
    snapshot_on: Mapped[date] = mapped_column(Date)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)  # before/after
```

**Draft migration** (it would be `0031`; not added to `migrations/`):

```python
"""bank listings (Caixa): normalized listings and daily change events

Revision ID: 0031
Revises: 0030
"""

import sqlalchemy as sa
from alembic import op

revision = "0031"
down_revision = "0030"


def upgrade() -> None:
    op.create_table(
        "bank_listings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("external_id", sa.String(20), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("modality", sa.String(24), nullable=False),
        sa.Column("property_type", sa.String(24), nullable=False),
        sa.Column("state", sa.String(2), nullable=False),
        sa.Column("city_name", sa.String(80), nullable=False),
        sa.Column("city_id", sa.Uuid(), sa.ForeignKey("market_cities.id")),
        sa.Column("neighborhood_raw", sa.String(120)),
        sa.Column("address_raw", sa.String(300), nullable=False),
        sa.Column("street_number", sa.Integer()),
        sa.Column("cep", sa.String(8)),
        sa.Column("neighborhood_id", sa.Uuid(), sa.ForeignKey("market_neighborhoods.id")),
        sa.Column("street_id", sa.Uuid(), sa.ForeignKey("market_streets.id")),
        sa.Column("building_id", sa.Uuid(), sa.ForeignKey("market_buildings.id")),
        sa.Column("match_level", sa.String(16)),
        sa.Column("list_price_cents", sa.BigInteger(), nullable=False),
        sa.Column("appraisal_cents", sa.BigInteger(), nullable=False),
        sa.Column("min_price_1st_cents", sa.BigInteger()),
        sa.Column("min_price_2nd_cents", sa.BigInteger()),
        sa.Column("area_total_m2", sa.Numeric(10, 2)),
        sa.Column("area_private_m2", sa.Numeric(10, 2)),
        sa.Column("area_land_m2", sa.Numeric(12, 2)),
        sa.Column("area_suspect", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("bedrooms", sa.SmallInteger()),
        sa.Column("parking", sa.SmallInteger()),
        sa.Column("financing_accepted", sa.Boolean()),
        sa.Column("accepts_fgts", sa.Boolean()),
        sa.Column("cash_only", sa.Boolean()),
        sa.Column("condo_debt_rule", sa.Text()),
        sa.Column("tax_debt_rule", sa.Text()),
        sa.Column("event_dates", sa.JSON(), server_default="[]", nullable=False),
        sa.Column("edital_url", sa.String(300)),
        sa.Column("detail_url", sa.String(300), nullable=False),
        sa.Column("detail_fetched_at", sa.DateTime(timezone=True)),
        sa.Column("photo_count", sa.SmallInteger()),
        sa.Column("estimate_center_cents", sa.BigInteger()),
        sa.Column("estimate_low_cents", sa.BigInteger()),
        sa.Column("estimate_high_cents", sa.BigInteger()),
        sa.Column("estimate_confidence", sa.String(8)),
        sa.Column("estimate_comparables", sa.Integer()),
        sa.Column("estimate_window_end", sa.Date()),
        sa.Column("first_seen_on", sa.Date(), nullable=False),
        sa.Column("last_seen_on", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("source", "external_id", name="uq_bank_listings_source"),
        sa.CheckConstraint("source IN ('caixa')", name="ck_bank_listings_source"),
        sa.CheckConstraint(
            "modality IN ('direct_online','online','open_bid','auction_sfi')",
            name="ck_bank_listings_modality",
        ),
        sa.CheckConstraint("status IN ('active','delisted')", name="ck_bank_listings_status"),
    )
    op.create_index("ix_bank_listings_last_seen_on", "bank_listings", ["last_seen_on"])
    op.create_index("ix_bank_listings_neighborhood_id", "bank_listings", ["neighborhood_id"])
    op.create_table(
        "bank_listing_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "listing_id",
            sa.Uuid(),
            sa.ForeignKey("bank_listings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("snapshot_on", sa.Date(), nullable=False),
        sa.Column("payload", sa.JSON(), server_default="{}", nullable=False),
    )
    op.create_index("ix_bank_listing_events_listing_id", "bank_listing_events", ["listing_id"])


def downgrade() -> None:
    op.drop_table("bank_listing_events")
    op.drop_table("bank_listings")
```

## Open questions for Filipe

1. **CRECI label: decided 27/11/2026.** No CRECI on bank listings. Rule 1 covers listings intermediated by a broker, and Caixa sells its own properties.
2. **Broker-accreditation channel.** Show it? It covers 1.975 agencies (535 in SP). Only agencies can be routed today: individual Casvitta brokers aren't on the list. Routing leads to them means a commission relationship we don't have yet.
3. **Terms.** Legal reading, or ask Caixa for written authorization to republish list facts and link to detail pages? Photos stay off until then.
4. **Leilão SFI.** Show only after the detail page has been read (both auction prices and dates), or show the 1st-auction price labeled "1º leilão"?
5. **Rule 13 copy.** A disclaimer on every bank listing, e.g. "A Casvitta não realiza leilões nem recebe pagamentos. A venda é feita pela CAIXA ou pelo leiloeiro oficial."
6. **Other banks next?** Same method (official list, stable ID, PII check). Each bank's format and terms need their own check.
7. **Daily churn.** Run `make -C research/caixa daily` for a week before deciding the detail-fetch budget.

## Reproduce

```
make -C research/caixa all     # fetch (cached per day) → parse → details (≤ 200, cached) → match → analyze
make -C research/caixa daily   # SP list + parse, once a day, for churn
```

Scripts:
- `fetch.py`: lists, brokers, detail sample.
- `parse.py`: typed table + profile, PII drop.
- `details.py`: detail fields.
- `match.py`: places + `tools.valuation`.
- `analyze.py`: `out/numbers.json` and the charts.
- `polite.py`: robots, rate limit, cache.

`raw/`, `cache/` and `out/` are git-ignored.
