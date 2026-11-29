# Prompts for Claude Design — public data in Casvitta (IPTU register, building permits, Banco Central, GeoSampa/IBGE)

One shared brief and five screen prompts. Paste the **shared brief** first, then one prompt per session, so each design stays a separate artifact to review.

Order: 1 IPTU register → 2 Building permits → 3 Banco Central rates → 4 GeoSampa/IBGE neighborhood → 5 Broker "Relatório de mercado" (uses 1–4) → 6 Backoffice data sources.

The designs go to a new canvas page **"Dados públicos"** and are exported to `docs/mockups/public-data/` (one folder per prompt, `desktop` / `mobile` / `states-components`, `.png` + `.html`, plus a README like `docs/mockups/seo/README.md`).

All sample numbers below are examples for the mockups. The sources and their fields still have to be checked against what each portal publishes today; the build prompt does that.

---

## Shared brief (paste first in every session)

```
You are designing screens for Casvitta, a São Paulo real-estate marketplace and broker platform. These screens add official public data to pages that already exist (or to new templates built one per neighborhood, building or street). Each design must work as a template: the same layout has to hold for a page full of data and for a page with little or none.

Read first, in the canvas: the design system pages ("Planta": foundations and components), the page "Páginas SEO" (valuation, ITBI calculator, building, neighborhood price, financing, street, listings), the marketplace property detail and the broker app dashboard. Reuse their layout, header, footer and components. Do not restyle them.

Design system "Planta" (binding):
- The property as an architectural project: fine 1px lines, a visible grid, numbers in a monospaced face. Calm, exact, transparent about money. Ink and paper ≈ 90% of every screen.
- Colors: ink-900 #0F1E3D (text, dark surfaces), ink-700 #23345A, ink-500 #4A5568 (muted text, labels), ink-300 #9AA5B8 (dashed borders, never text), ink-200 #D6DCE5 (lines, card borders), ink-100 #EEF1F5 (chips), paper #F5F7FA (background), surface #FFFFFF (cards). Blue only for action: blue-600 #1D4ED8, blue-700 #1739A6, blue-50 #EAF0FD. Yellow only for attention: yellow-400 #F2B23A (ink-900 text on it), yellow-50 #FDF3DC. Green #157F4C / red #B42318 only for meaning, never decoration.
- Type: Familjen Grotesk 600 for headings; IBM Plex Sans for body; IBM Plex Mono with tabular numbers for every price, metric, date, rate and CRECI number.
- Layout: spacing 4/8/12/16/24/32/48/64; radius 4 chips, 6 buttons/inputs, 10 cards; 1px ink-200 borders instead of shadows. Mobile-first: 390 px first, then 1440 px. Body copy ≤ 65 characters per line. Lucide icons at 1.6 stroke. No emoji, no stock-photo heroes. Maps: flat, ink lines on paper, one blue marker for the subject, ink-500 dots for the rest; no satellite imagery.
- Badges: "Simulação · não é aprovação" on every financing number; "CRECI-SP 000.000-F" on every listing and broker card; "Estimativa · não é garantia" on every estimate; "Patrocinado" on paid Destaques; "Demonstrativo" (yellow-400, 11px bold uppercase) once near the top of every mockup, because the numbers are examples.
- Voice (all UI copy in Brazilian Portuguese): exact and calm, no hype, no exclamation marks. Formats: R$ 690.000, 68 m², 10,49% a.a., dates dd/MM/aaaa, times 14h30.

Rules that change the design:
- Every block of public data carries its source and date in caption style, e.g. "Fonte: Prefeitura de São Paulo — Cadastro Imobiliário Fiscal (IPTU) · Atualizado em 15/10/2026". Put an info tooltip where a term needs explaining (área construída, valor venal, setor censitário, taxa média).
- Privacy: public data is still about people. Never show a single unit, an owner's name, a unit's valor venal or IPTU bill, a SQL (contribuinte) number, or anything that points to one household. Show buildings, streets and neighborhoods as aggregates. Census data only by neighborhood (never by census tract on a map).
- No rankings that judge places or people: no "bairro seguro/perigoso", no "melhor/pior bairro", no income heat map. Neighborhood profile numbers are neutral facts with their source.
- Nothing is promised that we do not have. A building under construction is a public fact (permit, developer, address); it is not inventory: no prices, no "lançamento à venda", no "garanta sua unidade". Interest is captured with the LeadAlertForm only.
- Rates from the Banco Central are market averages reported by banks, not offers. Never "melhor banco" or "melhor taxa"; say "taxa média informada ao Banco Central". No investment advice.
- Listings shown are only Casvitta listings, each with its broker's CRECI (owner listings carry "Anúncio do proprietário" instead). No placeholder listing cards: when there are none, an empty state with the alert form.
- Paid Destaques ("Patrocinado") may appear only inside a listings block whose filters they match, never in a data block and never above the data.
- No AI-written text on these pages. Where the broker app shows generated text, it carries "Feito por IA".

Lead capture component ("LeadAlertForm", already designed in "Páginas SEO", reuse it): name, WhatsApp, optional email, intent radio (varies by page), consent "Aceito ser contatado sobre imóveis" unchecked and required, privacy line. Success: "Pronto. Avisaremos pelo WhatsApp quando houver novidade."

For every screen deliver: mobile 390 and desktop 1440; every state listed in the prompt; component callouts for anything new (name, purpose, props, states). Reuse existing components where they fit: StatTile, DataTable, PropertyCard, FinancingSimulation, Badge, Chip, Tabs, SegmentedControl, EmptyState, LoadingState, ErrorState, LeadAlertForm, SourceLine.
```

---

## 1. IPTU register — building facts and a better valuation

```
Source: Prefeitura de São Paulo open data, Cadastro Imobiliário Fiscal (the IPTU base). One row per tax unit: address, lot, built area, land area, year of construction, use (residencial, comercial…), building standard (padrão), number of floors. We publish only aggregates per building, street and neighborhood.

What it is for: building and street pages become complete even where ITBI sales are few, and the valuation tool ("Quanto vale meu imóvel") can confirm the owner's area and year from the register. Both bring owner leads.

A) Building page (/condominio/sao-paulo/[bairro]/[predio]) — new block "Sobre o prédio", placed right after the hero:
- FactGrid: ano de construção (1998), andares (14), unidades (56), área construída típica ("62–75 m²", from the register, rounded to 5 m²), padrão da construção ("Médio", tooltip with the Prefeitura's definition), uso (Residencial).
- One-line lead built from the facts: "Prédio residencial de 1998, com 14 andares e 56 unidades, na Rua Domingos de Morais."
- Small comparison row: "Prédios vizinhos: construídos entre 1972 e 2015 · mediana 1994".
- SourceLine for IPTU next to the existing ITBI SourceLine (two sources, one line each).
- States: full; register found but no ITBI sales (facts only, prices block shows the existing "poucas vendas registradas"); building not matched in the register (block hidden, no empty box); mixed-use building (uso "Misto", units split residencial/comercial).

B) Valuation tool (/quanto-vale-meu-imovel) — after the address is chosen:
- "Encontramos este prédio no cadastro da Prefeitura" card: year, floors, typical area. The owner picks their unit size from a short list of the areas that exist in the building ("62 m²", "68 m²", "75 m²", "Outra área") instead of typing it; "Outra área" opens the existing input.
- The result shows "Área usada: 68 m² (cadastro da Prefeitura)" or "(informada por você)".
- States: building matched; address matched to a house (single unit: no list, prefilled area with "Confira a área"); not matched (current flow, unchanged); owner edits the area (label changes to "informada por você").

C) Street page (/rua/...) — block "Prédios nesta rua": DataTable of buildings (name or number, ano, andares, unidades, mediana de preço when the ITBI gate passes, link to the building page). Sort by number along the street. States: many buildings (paginate at 20), houses only (show "Rua principalmente de casas · 84 imóveis no cadastro"), none.

Sample data: Edifício "Domingos 1200" (fictitious), Rua Domingos de Morais, Vila Mariana; 1998; 14 andares; 56 unidades; 62–75 m²; padrão Médio.
New components: FactGrid, UnitAreaPicker, BuildingsOnStreetTable.
```

---

## 2. Building permits and occupancy certificates — "Obras e prédios novos"

```
Source: Prefeitura de São Paulo open data on building licensing: approval and execution permits (alvarás de aprovação / execução) and occupancy certificates (Certificado de Conclusão, the "habite-se"). Each record: process number, address, kind of work (nova edificação, reforma…), use, number of units and floors when given, built area, the owner company (CNPJ) as registered, issue date.

What it is for: a public "what is being built here" page per neighborhood, a block on neighborhood and street pages, and a staff list of developers to approach for the future Developer OS. A broker sees new buildings in their regions as a reason to prospect owners and buyers.

A) Public page /obras/sao-paulo/[bairro] — "Obras e prédios novos na Vila Mariana":
- H1 + lead from data: "Em 12 meses, a Prefeitura aprovou 9 prédios residenciais novos na Vila Mariana, somando cerca de 1.140 unidades."
- StatTiles: alvarás de prédios novos (12 meses), unidades aprovadas, habite-se emitidos, change vs previous 12 months.
- Map + list of works. Each ConstructionCard: address (street and number range, not the process number), stage chip ("Aprovado" / "Em obra" / "Concluído (habite-se)"), use, unidades, andares, área construída, empresa responsável as registered (name only; no CNPJ on the public page), dates as month/year. No renders, no prices, no "à venda".
- Below each card a quiet line: "Informação pública da Prefeitura. A Casvitta não vende unidades desta obra."
- LeadAlertForm "Quer saber quando houver imóveis à venda neste prédio?", intent: Comprar / Investir / Só acompanhando. This is interest capture only.
- Internal links: neighbor neighborhoods' obras pages, the neighborhood price page.
- States: many works (filters: estágio, uso, tamanho); one work; none in 12 months ("Nenhum prédio novo aprovado nos últimos 12 meses" + the 5 latest older ones); work with missing unit count ("Unidades não informadas").

B) Block "Obras no bairro" on the neighborhood price page and on the street page: 3 cards max + "Ver todas as obras".

C) Broker app (Início) — card "Prédios novos na sua região": up to 3 works in the broker's regions with stage and units, one action "Ver no mapa". No outreach action here. States: some, none, broker without regions set ("Escolha seus bairros para ver obras novas").

D) Backoffice — "Incorporadoras" list for staff (feeds the /incorporadoras waitlist and later Developer OS): DataTable by company (name, CNPJ, obras in 24 months, unidades, bairros, last permit, status in our waitlist: "Na lista de espera" / "Não contatada"). Row opens a side panel with their works. Actions: "Marcar como contatada", "Adicionar nota". No message sending from here. States: loading, empty filter, read-only role.

Sample data: 9 obras residenciais, 1.140 unidades, 4 habite-se in 12 months in Vila Mariana; example card "Rua Cubatão, 600–650 · Em obra · Residencial · 128 unidades · 22 andares · 11.400 m² · alvará 03/2026".
New components: ConstructionCard, StageChip, WorksMap, DeveloperTable.
```

---

## 3. Banco Central rates — financing with today's numbers

```
Source: Banco Central do Brasil open data: the SGS time series (Selic, IPCA, average mortgage rates and volumes) and the published average interest rates per bank for real-estate financing. Updated weekly/monthly. The financing simulator's default rate comes from here (it stays a simulation).

What it is for: financing pages always show a current, sourced rate; a new public page answers "qual a taxa de juros do financiamento imobiliário hoje"; people subscribe to a rate alert (lead).

A) Public page /juros-financiamento-imobiliario — "Taxa de juros do financiamento imobiliário hoje":
- Hero number: "Taxa média de mercado: 11,2% a.a." (mono, value style) with period ("média de 20/10 a 26/10/2026") and change vs 4 weeks and vs 12 months (green/red only for direction, with an arrow and text, never color alone).
- Line chart, 5 years, monthly: average mortgage rate with Selic as a second, muted line. Hover shows month and both values. Accessible table toggle below the chart.
- "Taxas médias por banco" DataTable: bank, taxa média a.a., modalidade (taxa de mercado / regulada), period. Default sort alphabetical, not by rate; the user may sort. Caption: "Média informada pelos bancos ao Banco Central. Não é oferta; a taxa do seu contrato depende do seu perfil." No "melhor" badges.
- "Quanto isso muda na parcela": FinancingSimulation reused, prefilled with the current average rate, R$ 690.000, 20% down, 30 years, SAC and Price side by side, with "Simulação · não é aprovação" and the lines on insurance and fees not included.
- LeadAlertForm "Receba um aviso quando a taxa mudar", intent: Vou financiar em até 6 meses / Mais para frente / Só acompanhando.
- Explainer H2s: "O que é a taxa média do Banco Central?", "Taxa de mercado ou regulada (SFH)?", "Selic e financiamento: qual a relação?". Short answers.
- States: normal; data late ("Dados do Banco Central atrasados. Última atualização em 12/10/2026", yellow-50 note, numbers still shown); bank list unavailable (block hidden, chart stays); error.

B) Existing financing pages (/financiamento/sao-paulo/[bairro]) and the property detail simulator: replace the fixed rate line with a RateSourceLine: "Taxa usada: 11,2% a.a. · média de mercado do Banco Central em 26/10/2026 · você pode mudar". Show the edited state ("Taxa informada por você").

C) Broker app — small card on Início "Juros esta semana: 11,2% a.a. (−0,1 p.p.)" with "Ver detalhes" to the public page. One card, no alert noise.

Sample data: average 11,2% a.a.; 4 weeks ago 11,3%; 12 months ago 10,6%; Selic 10,75% a.a.; 6 banks with averages between 10,4% and 12,9% (use fictitious names "Banco A"…"Banco F" in the mockup).
New components: RateHero, RateHistoryChart (with table toggle), BankRatesTable, RateSourceLine.
```

---

## 4. GeoSampa / IBGE — the neighborhood guide and "perto do imóvel"

```
Sources: GeoSampa (Prefeitura de São Paulo map data: metro/train stations and lines, bus corridors, public schools, health units, parks, bike lanes, markets) and IBGE (Censo 2022 aggregates: population, households, age profile, average household income), aggregated to the neighborhood. School quality from INEP (IDEB) only if shown with its own source and year.

What it is for: the neighborhood guide (/bairros/sao-paulo/[bairro]), designed as "later" in the SEO pages, now becomes buildable; listings and building pages gain "O que tem perto". SEO traffic → buyer leads and Destaques.

A) Neighborhood guide /bairros/sao-paulo/[bairro] — "Morar na Vila Mariana":
- H1 + lead from data: "Vila Mariana tem 3 estações de metrô, 24 escolas públicas e 6 parques e praças grandes. Em 12 meses, 2.109 imóveis foram vendidos aqui."
- Section "Transporte": stations with lines (line chips in ink, not the official line colors, with the line number/name as text), bus corridors, bike lanes in km.
- Section "Escolas e saúde": counts by type (EMEI, EMEF, estadual, UBS, hospital) and a short list of the nearest to the neighborhood center. IDEB shown only as "IDEB 2023: 6,1" with source, no ranking.
- Section "Parques e lazer": parks with area in m².
- Section "Quem mora aqui" (IBGE): population, households, share of residents by age band (simple bar), average household income for the whole neighborhood as one number with source and year. No map of income, no comparison language.
- Section "Preços": links into the existing neighborhood price, valuation and listings pages (StatTiles reused).
- Map with layers toggled by chips (Transporte, Escolas, Saúde, Parques). Keyboard-operable; every layer also listed as text.
- Listings block (only Casvitta listings, CRECI on each; Patrocinado rules apply) or the empty state with LeadAlertForm, intent: Comprar / Alugar / Vender.
- Internal links: neighbor neighborhoods' guides.
- States: full; neighborhood with few points (sections with zero items say so in one line, e.g. "Sem estação de metrô no bairro · a mais próxima é Ana Rosa, a 1,2 km"); census data missing; map failed to load (lists stay).

B) "O que tem perto" block on the marketplace property detail and the building page: up to 6 rows, distance on foot in minutes and meters ("Metrô Vila Mariana · 6 min a pé · 450 m"). Distances are straight-line estimates: caption "Distâncias aproximadas, em linha reta." States: full, partial, none within 1 km.

C) Search results filter chip "Perto do metrô (até 1 km)" and the matching badge on PropertyCard ("6 min do metrô").

Sample data: Vila Mariana: estações Vila Mariana, Santa Cruz, Ana Rosa; 24 escolas públicas; 9 UBS/AMA; Parque da Aclimação nearby; população 130 mil; renda média domiciliar R$ 9.800 (Censo 2022, example).
New components: NeighborhoodSection, PoiList, LayerChips, NearbyBlock, LineChip.
```

---

## 5. Broker app — "Relatório de mercado do imóvel"

```
Where: Broker OS, from a property's page (Imóveis › imóvel › "Relatório de mercado") and from a contact who is an owner. The broker generates a one-page report about a property to send to its owner, to win or keep the listing. Uses ITBI (already in Casvitta), IPTU register, permits, Banco Central and GeoSampa.

Screens:
A) Builder (desktop + mobile): left column choose blocks (checkboxes, all on by default): Valor estimado (ITBI comparables, "Estimativa · não é garantia"), Sobre o prédio (IPTU), Vendas no bairro (ITBI), Obras por perto (permits), Juros hoje (Banco Central), O que tem perto (GeoSampa). Right: live preview of the report. Header of the report: broker name, photo, CRECI badge, contact; Casvitta mark small.
- "Mensagem para o proprietário" text area, empty by default; an optional "Sugerir texto" button produces a draft that carries "Feito por IA" and uses only numbers from the report.
- Actions: "Copiar link", "Baixar PDF", "Enviar pelo WhatsApp" (opens the broker's WhatsApp with the link; nothing is sent by Casvitta).
B) Public report page (what the owner opens, mobile first): read-only, no login, the broker's contact as the only action, each block with its SourceLine, the "Demonstrativo" badge only in the mockup. Link expires after 30 days ("Este relatório expirou. Peça um novo ao seu corretor.").
C) Report views on the property page: "Visto 3 vezes · último em 26/11/2026 às 19h12".

Plan gate: which plans include it is not decided. Design the locked state generically ("Disponível em planos com Relatório de mercado" + "Ver planos"), with the block list visible and the preview blurred-free but greyed (no fake data).
States: full data; property outside coverage (Valor estimado block disabled with the reason); building not in the register; generating PDF; link copied (toast); expired link.
Sample data: the demo property, Apartamento · Rua Domingos de Morais, Vila Mariana, R$ 690.000, 68 m², 2 quartos, 1 vaga; broker Ana Ribeiro, CRECI-SP 000.000-F.
New components: ReportBlockPicker, ReportPreview, ReportViewsLine.
```

---

## 6. Backoffice — "Dados públicos" (staff)

```
Where: admin.casvitta.com.br, menu Configurações › "Dados públicos". For staff to see that each source is fresh and what each refresh changed. Admin and Operações can run a refresh; others read only.

Screen:
- One row per source (ITBI, Cadastro IPTU, Alvarás e habite-se, Banco Central, GeoSampa, IBGE Censo, Receita CNPJ): last successful refresh (dd/MM/aaaa HHhMM), next scheduled, rows read / accepted / rejected, status chip (Em dia / Atrasado / Falhou), license and attribution text, "Ver execuções".
- Run history side panel: each run with duration, counts, changes ("+12 prédios no cadastro", "+3 alvarás na Vila Mariana", "taxa média 11,3% → 11,2%"), the first 20 rejected rows with reason, and "Baixar rejeitados (CSV)".
- Action "Atualizar agora" with a confirm dialog that says how long it usually takes and that public pages refresh after the run.
- Pages affected: for the last run, how many public pages changed and were sent to search engines.
States: all fresh; one late (yellow), one failed (red, with the error text and "Tentar de novo"); running (progress); read-only role (no actions).
New components: SourceStatusTable, RunHistoryPanel.
```
