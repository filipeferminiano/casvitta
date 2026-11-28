# PROMPT: Design the bank-owned properties pages (Caixa): public listing, detail, neighborhood module, backoffice

> For Claude Design. Paste everything below the line. The backend already exists and is switched off; these designs decide what the public sees. UI copy in **pt-BR**, this brief in English.

---

## 1. What this is

Casvitta (casvitta.com.br) is a Brazilian real-estate platform: a property marketplace plus a SaaS for brokers. It also publishes free price pages built from **ITBI**, the São Paulo city records of what buyers actually paid:
- price per m² by neighborhood, street and building;
- the "Quanto vale meu imóvel" estimate.

**New:** properties that **Caixa Econômica Federal sells itself**. These are repossessed homes, which Caixa sells through four modalities. Caixa publishes them every day in an official list. We download that list, match each property to our neighborhoods, streets and buildings, and price it against what people actually paid nearby.

**Our edge over existing auction sites:** next to Caixa's price we show **what buyers really paid in the same place and size range, with the number of sales behind it**. Those sites only repeat Caixa's own "desconto", which is measured against Caixa's own appraisal. In São Paulo city, that appraisal runs about 13 % above real paid prices.

## 2. Read first

| What | Where |
|---|---|
| Product rules, language and formatting | `CLAUDE.md` (§2 language, §4 rules 3, 5, 7, 12, 13) |
| Design system: tokens, components, voice | `docs/DESIGN_SYSTEM.md` |
| Marketplace property detail (layout to reuse) | `docs/mockups/13-marketplace-property-detail` |
| Search results (list + map) | `docs/mockups/53-search-results` |
| Current auction page (capture only, will change) | `docs/mockups/59-auction-landing-desktop`, `60-…-mobile`, `61-auction-confirmation-mobile` |
| "Quanto vale" and neighborhood price pages (estimate visuals, gates, sample size) | `docs/mockups/seo/01-valuation`, `seo/04-neighborhood-price` |
| Backoffice shell and patterns | `docs/mockups/backoffice/` (README) |
| Data research with all the numbers below | `docs/research/CAIXA_DATA_EVALUATION.md` |
| API shapes (exact fields) | `apps/api/app/domains/bank_listings/schemas.py` |

## 3. Rules the design must respect

1. **No CRECI on these listings.** Caixa sells directly; no broker intermediates. Don't add a broker card or a CRECI line.
2. **Casvitta is not the seller and not the auctioneer** (rule 13). Every detail page states it, for example: "A venda é feita pela CAIXA. A Casvitta não realiza leilões nem recebe pagamentos." The main action links out: "Ver na CAIXA" and "Edital".
3. **The estimate is labeled and never a promise** (rule 12 spirit). Always show:
   - the range, not a single number;
   - the number of sales behind it ("a partir de 40 vendas registradas");
   - "Estimativa · não é laudo" and "Não é recomendação";
   - the data period ("vendas até ago/2026").
   - It is shown only with confidence **média** or **alta**; otherwise the block explains why there is none.
4. **Never call it a deal.** No "oportunidade", "abaixo do mercado", "desconto imperdível", no red sale badges. When Caixa's price is below the estimate's low end, the wording is factual: "Abaixo das vendas registradas na região". The comparison always carries its sample size.
5. **Missing data says "Não informado"** and is never guessed:
   - **Occupancy is never published by Caixa.** Show "Ocupação: Não informado" with a short "Confira no edital ou com a CAIXA".
   - **Debts are rules, not amounts.** Example: "Condomínio: por conta do comprador até 10 % do valor de avaliação; acima disso, a CAIXA paga". Never invent a debt value.
6. **No photos hosted.** We don't download or show Caixa's photos (terms not cleared). Design a no-photo card and hero: property type icon, neighborhood map tile or a typographic block, plus "Fotos na página da CAIXA".
7. **Demo data** shows the yellow "Demonstrativo" badge (rule 7). The development fixture is all demo.
8. **pt-BR formatting:**
   - BRL `R$ 690.000` / `R$ 6.563,40`;
   - dates `dd/MM/yyyy`;
   - times `10h` / `14h30`;
   - areas `68 m²`.
   - Write copy from the buyer's side: short, plain, no jargon.
9. **Accessibility:** 4.5:1 text contrast, 44 px targets, visible focus, real buttons and links, and no color-only meaning (status chips carry text).

## 4. The data you can show (per property)

| Field | Notes | Coverage |
|---|---|---|
| Modality | `Venda Direta Online` · `Licitação Aberta` · `Leilão SFI` · `Venda Online` | 100 % |
| Property type | Apartamento, Casa, Terreno, Comercial, Rural | 100 % |
| City, state, Caixa's "Bairro" (free text, often the district) | | 100 % |
| Our neighborhood (link to our price page) | São Paulo city only, 93 % matched | |
| Address as Caixa writes it | `RUA X, N. 120, APTO 31` | 100 %; number on 77 % |
| Caixa price | **Leilão SFI: this is the 1st-auction minimum** | 100 % |
| Valor de avaliação (Caixa's appraisal) | | 100 % |
| 1st and 2nd auction minimums | Leilão SFI only, after the detail page is read; 2nd ≈ 80 % of 1st | |
| Dates | "1º Leilão 15/12/2026 10h", "2º Leilão 22/12/2026 10h", "Licitação 10/12/2026 10h" | auctions and licitações |
| Areas: total, private ("área privativa"), land | | private 95 %, total 75 %, land 41 % |
| Bedrooms, parking | | 85 %, 50 % |
| Accepts financing (yes/no) | Only 6 % yes | 100 % |
| Accepts FGTS, cash only | From the detail page; else "Não informado" | |
| Condomínio and tax debt rules | Text rule, no amounts | detail page |
| Edital link, Caixa page link | | edital: auctions/licitações |
| Price history | "R$ 452.000 → R$ 430.000 em 28/11/2026" | |
| First seen, last seen, removed on | | |
| Casvitta estimate | Low, center, high, confidence (alta/média), number of sales, data window end | ~67 % of matched São Paulo properties |
| Price vs estimate | `below_range` / `within_range` / `above_range` | when there is an estimate |

**What the price comparison uses:** Caixa's price for Venda Direta, Venda Online and Licitação. For **Leilão SFI**, the 2nd-auction minimum, because the 1st is often the outstanding debt and sits above the appraisal. Until the detail page is read, an SFI property has no comparison.

**Why a property may have no estimate.** Each case needs its own short explanation in the empty state:
- Fewer than 10 comparable sales: "Poucas vendas registradas nesta região para estimar".
- Confidence baixa: hidden, same message.
- City outside our price data (only São Paulo city today): "Ainda não temos vendas registradas para esta cidade".
- Land, commercial or rural: "Estimativa só para apartamentos e casas".
- Area missing or inconsistent: "Área não informada pela CAIXA".

## 5. Realistic volumes (to make the mockups believable)

- Brazil: **21.106** properties.
- São Paulo state: **3.488**. São Paulo city: **794**; Ribeirão Preto 319; Bauru 150.
- São Paulo city by modality: Leilão SFI 536, Licitação Aberta 185, Venda Direta Online 69, Venda Online 4.
- Typical São Paulo apartment price: p10 R$ 132 mil, median R$ 232 mil, p90 R$ 337 mil.
- Price ÷ estimate (median), São Paulo:
  - Licitação Aberta 0,71 (80 % below the range);
  - Venda Direta 0,68 (70 % below);
  - Leilão SFI 1st-auction price 1,18 (10 % below).
- Turnover is high: of the April list, only 6 % were still listed in November, and 96 % of those had a lower price. Unsold auction properties come back as "Venda Direta Online".

**Use fictitious addresses in every mockup.** Never show a real Caixa listing. The development fixture uses "Avenida dos Ipês Fictícios, 45 · Vila Mariana", "Rua das Acácias Fictícias, 120 · Vila Mariana" and "Alameda das Palmeiras Fictícias, 10 · Moema".

## 6. Screens to design

### P1 · `/leilao` becomes a listing page: "Imóveis da CAIXA e leilões"
- Desktop 1440 and mobile 390.
- Replaces the capture-only J9/J10. Keep their "Antes de dar um lance" block (occupancy, debts, short deadlines, financing not always accepted) and the WhatsApp "Avise-me" form as the secondary action. It's for when nothing matches, or for alerts.
- **Filters:** cidade, bairro, modalidade, tipo, faixa de valor, "Aceita financiamento", "Aceita FGTS", and "Abaixo das vendas registradas" (only where estimates exist).
- **Sort:** mais recentes, menor preço, data do leilão.
- **Card anatomy** (no photo):
  - type and modality chip, neighborhood, area, bedrooms;
  - Caixa price (for SFI: "1º leilão R$ X · 2º leilão R$ Y" plus the next date);
  - Caixa's appraisal in small text;
  - a compact estimate bar with the sales count, or the reason it's missing.
- **Map view**, as in J3.
- **States:** city with no listings, filters with zero results, city outside our price data (listings shown without estimates plus a single explanation), loading.

### P2 · Property detail: `/leilao/caixa/{id}`
- Desktop and mobile. Reuse P1's (13) structure where it fits.
- **Header:** type · neighborhood · city, modality chip, "Venda pela CAIXA", and "Demonstrativo" when demo.
- **Price block, one variant per modality:**
  - **Venda Direta Online / Venda Online:** price, appraisal, "Proposta direto na CAIXA".
  - **Licitação Aberta:** minimum bid, date and time, edital.
  - **Leilão SFI:** two steps, 1º leilão and 2º leilão, with prices and dates. Show which step is next or current, and the past state ("1º leilão encerrado sem lance" isn't known to us, so say "Após 15/12, vale o 2º leilão").
- **"Quanto pagaram por aqui"** comparison:
  - estimate range bar with Caixa's price marked and the sales count;
  - confidence label (alta/média);
  - link "Ver preços em Vila Mariana" to our neighborhood page;
  - the §3.3 labels.
  - Variants: below range, within range, above range, and each "no estimate" reason from §4.
- **Condições:** financiamento, FGTS, à vista only, debts rules, and occupancy "Não informado". Each line shows Sim / Não / Não informado as text, not only icons.
- **Histórico:** when it appeared, price changes, modality changes.
- **Antes de dar um lance:** the short checklist, plus "Leia o edital e, se puder, consulte um advogado".
- **Actions:** primary "Ver na CAIXA", secondary "Baixar edital" and "Avise-me de imóveis parecidos" (WhatsApp opt-in).
- **States:** removed from Caixa's list ("Este imóvel saiu da lista da CAIXA em 28/11/2026"; keep the page readable, actions disabled), SFI before the detail page is read (2nd price "Em breve"), no estimate, demo.

### P3 · Module on the neighborhood price page (`seo/04-neighborhood-price`)
- "Imóveis da CAIXA em Vila Mariana": 3 cards and "Ver todos".
- Zero state: hidden.

### P4 · Badge in marketplace search (`53-search-results`)
- How a Caixa property appears among regular listings: a "Venda pela CAIXA" chip and no broker line.
- Or show it as a separate tab. Show both options.

### BO23 · Backoffice "Imóveis de bancos" (staff)
- Same shell as BO1–BO22. Sidebar entry under "Marketplace e SaaS".
- **Health strip:**
  - last run (Sucesso / Falhou with reason: "Lista encolheu demais (count_jump)", "Bloqueado pela CAIXA (HTTP 403)", "Formato mudou");
  - list date generated by Caixa;
  - rows, new, removed, price changes;
  - detail pages read (e.g. 300 of 300).
- **Counts:** active 21.106, removed, by modality, top states.
- **São Paulo quality:**
  - match levels: prédio 446, bairro + rua 126, rua única 41, só bairro 122, sem correspondência 59;
  - estimate confidence: alta 61, média 432, baixa 26.
- **Table:** filters by state, status and match level. Columns: id, modality, type, city / Caixa bairro → our neighborhood, price, 2nd auction, estimate + confidence, "área suspeita" flag, detail read at, last seen.
- **Status line:** "Páginas públicas: desligadas" (they stay off until the legal reading of Caixa's terms).
- **States:** never run, last run failed, blocked, read-only role.

## 7. Decisions still open: show variants, don't pick silently

1. **Second action on the detail page:**
   - (a) only links to Caixa;
   - (b) "Falar com um corretor credenciado pela CAIXA". Caixa accredits ~2.000 agencies, 535 in SP; we may route leads to them later.

   Design (a) as the default and (b) as a variant.
2. **SFI price on the card:** "1º R$ X · 2º R$ Y" vs only the next applicable price.
3. **P4:** mixed into results with a chip, or a separate tab.

## 8. Deliverables

- In the design canvas, on the marketplace page, in a new section "Imóveis de bancos (CAIXA)"; BO23 on the backoffice page after BO22.
- Export PNG + HTML with the same names to `docs/mockups/`:
  - `62-bank-listings-search-desktop`, `63-bank-listings-search-mobile`, `64-bank-listings-search-states`;
  - `65-bank-listing-detail-desktop`, `66-bank-listing-detail-mobile`, `67-bank-listing-detail-states` (each modality, each no-estimate reason, removed);
  - `68-neighborhood-bank-module`, `69-search-results-bank-chip`;
  - `backoffice/23-bank-listings`, `backoffice/23-bank-listings-states`.
- Add them to `docs/mockups/README.md`, and note in `DEVIATIONS.md` that J9/J10 change from capture to listing.
- Write all copy into the mockups in pt-BR: labels, empty states, disclaimers. The build reads it from there.
