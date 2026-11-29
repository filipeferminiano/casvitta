# PROMPT: Indexed supply screens (public M1–M4, A1, A3, A4; backoffice BO32–BO39): corrections, missing states, export

> For Claude Design, on the canvas "Casvitta — Primeira entrega". Paste everything below the line. Most of these screens are already drawn there. This brief lists the corrections to apply, the states that are still missing, and the exports the build needs, in the order the code needs them. UI copy is in **pt-BR**; this brief is in English.

---

## 1. What this is

Casvitta (casvitta.com.br) is a Brazilian real-estate marketplace plus a SaaS for brokers. We rank in Google for street pages ("Apartamentos à venda na Rua Domingos de Morais"), but many of those streets have few or no listings from our clients.

**Indexed supply** fills that gap, in five steps:
1. Search Console tells us which streets have demand. These are the **target streets**.
2. We collect listings on those streets from agencies' own websites and score them.
3. Staff approve them, and they appear on the street pages next to our clients' listings. On the page they show as "Imóvel indexado".
4. A buyer's contact request on an indexed listing is stored as a **marketplace lead**. It stays unmonetized until an agency subscribes.
5. When an agency piles up enough stored leads, staff send it a **proposal**.

**What's already built (API, no screens yet):**
- target streets, from Search Console demand or the "Páginas" CSV export;
- their priority score;
- staff add / pause / resume;
- the crawl-run import.

The code for every other screen comes after its design is exported.

## 2. Read first

| What | Where |
|---|---|
| Product rules, language, formatting, crawling decisions | `CLAUDE.md` (§2, §4, §8, especially §8.5 indexed listings) |
| The full build brief (data, gates, scores, permissions) | `docs/prompts/PROMPT_SUPPLY_CRAWLER_BUILD.md` |
| Design system | `docs/DESIGN_SYSTEM.md` |
| Property detail to extend (M2/M3 are variants of it) | `docs/mockups/13-marketplace-property-detail`, route `/imovel/[slug]` |
| Street and neighborhood listing pages (M4 changes them) | `docs/mockups/seo/` street pages |
| Card variant precedent | the Caixa card in `docs/mockups/bank/` (BankListingCard) |
| Backoffice shell, tables, filters, drawers, audit patterns | `docs/mockups/backoffice/` (README), BO17–BO22 prospecting, BO6 moderation, BO21 import |
| BO32 exact fields | `apps/api/app/domains/supply/targets.py` (`TargetOut`, `TargetPage`, `DemandStatus`) |

## 3. Corrections to apply on the canvas (owner decisions; they override what is drawn)

1. **Drop A2 "Autorizar fotos"** and every photo-authorization element:
   - **BO34:** remove the banner "Fotos não autorizadas · pedido enviado".
   - **BO36:** remove the photo-authorization block.
   - **A1:** remove the link "Autorizar o uso das fotos".
2. **Photo labels on M1, M2 and M3** are exactly one of these, in this order of preference:
   - "Fotos: {nome da imobiliária}" (agency photos, never altered);
   - "Fachada · foto Casvitta";
   - "Imagem: Google Street View · © Google";
   - the "Foto em breve" plate.
3. **M2 and M3 are not new pages.** They are the existing `/imovel/[slug]` property screen with an *indexed* variant:
   - an agency block (name + CRECI-J) instead of the broker card;
   - **no description text** and **no outbound link**, and no agency or broker phone/e-mail;
   - the street without number, plus "número após o contato".
   Draw them as variants of mockup 13, not as a separate layout.
4. **A4 plan step reads the plan catalog.** There is no "Corretor R$ 99" plan. Use the catalog plans: Grátis, Essencial R$ 49, Automação R$ 149, Pro R$ 299, Imobiliária a partir de R$ 499. Never show a discount, trial or promotion.
5. **BO37 "Valor potencial"** = the number of distinct agencies with unmonetized leads × each agency's suggested plan monthly price. It is labeled "Estimativa" and is not "leads × preço".
6. **BO32 "Lacuna"** keeps the designer's definition: demand at or above the threshold (300 impressions in 28 days) and fewer than 3 **client** listings. Indexed listings are not counted.
7. **Sidebar:** hide sections for modules that don't exist yet (Viagens, Empresas, Afiliados, AdOps) instead of showing dead links. Add the "Oferta" section (Ruas-alvo, Fila, Fontes e execuções, Analytics) and "Leads" (Leads do marketplace, Usuários).

## 4. Rules every screen keeps

- **Portal content is never shown.** Nothing from ZAP, Viva Real, OLX, QuintoAndar or Imovelweb appears publicly: no counts, text or photos. In the backoffice, portal data appears only as internal counts ("anúncios em portais") on BO35/BO36.
- **No marketing jargon in primary UI:** no CPM, CTR or CPC. Say "pessoas que viram", "cliques", "pedidos de contato".
- **Formatting:**
  - BRL `R$ 690.000`;
  - dates `dd/MM/yyyy`;
  - times `14h03`, or `14h` on the hour;
  - areas `68 m²`;
  - phones `(11) 92740-8912`, masked in lists as `(11) 9•••-••12`.
- **Accessibility:** 4.5:1 contrast, 44 px targets, visible focus, real buttons and links, and status chips carry text, never color alone.
- **Demo data** shows the yellow "Demonstrativo" badge.

## 5. Screens, in build order

Each screen needs desktop, plus mobile where noted, and a **states sheet** (loading, empty, error, permission-denied/masked). Export each as **PNG + HTML** with the exact copy.

### First: BO32 Ruas-alvo (`bo/oferta/ruas`), because the API is ready

The table, one row per street × transaction (`venda` / `aluguel` / `ambos`), highest priority first. Columns:
- rua;
- bairro;
- transação;
- status chip (`Ativa` = demand above threshold · `Manual` = added by staff · `Pausada`);
- impressões 28 dias;
- cliques;
- posição média;
- imóveis de clientes;
- imóveis indexados (0 until launch);
- prioridade.

A "Lacuna" marker shows on rows that qualify (definition in §3.6).

**Header:**
- "Dados do Search Console até dd/MM/yyyy";
- the threshold ("a partir de 300 impressões em 28 dias");
- the source state: "Search Console conectado", or "Usando o CSV enviado em dd/MM/yyyy" when the API is off;
- filters: status, "Só lacunas";
- actions: "Adicionar rua", "Enviar CSV do Search Console", "Recalcular agora" (operations, commercial and admin only).

**Row detail (drawer):**
- the priority broken into its parts: impressões × peso da posição × lacuna de oferta, with each value;
- the pages that fed it (up to 20 URLs);
- the 28-day window;
- who changed the status, and why.

**Actions:**
- **Adicionar rua:** paste the link of one of our street pages; transaction comes from the link, editable; reason required, at least 3 characters.
- **Pausar / Retomar:** reason required.
- **CSV upload:**
  - choose file, period end date (default yesterday), period length (default 28 days);
  - show a result line ("312 páginas importadas · ruas-alvo recalculadas").

**States:**
- no Search Console data yet, with a CTA to connect or upload the CSV;
- wrong file, with the API's message: "Não reconhecemos o arquivo. Exporte "Páginas" no Search Console (Desempenho › Páginas › Exportar › CSV) e envie o arquivo sem alterar as colunas.";
- file too large, over 5 MB;
- link that is not a street page: "Não encontramos uma rua nesse endereço…";
- read-only role, where actions are hidden;
- finance role, which has no access to this screen.

### BO35 Fontes e execuções (`bo/oferta/fontes`)

- **Sources table**, one row per agency website:
  - domain;
  - agency;
  - detected platform;
  - robots.txt status (`Permitido` / `Bloqueado pelo robots.txt` / `Bloqueou o robô`);
  - last run;
  - health (`OK` / `Degradada` / `Falhando`);
  - an on/off kill switch (Admin only, reason required, audited).
- **Runs table:**
  - source;
  - started/finished;
  - operator ("claude_code" or a staff name);
  - pages fetched;
  - pages skipped by robots;
  - stopped reason (bloqueio, CAPTCHA, limite diário);
  - rows read / created / to review;
  - status (`OK`, `Degradada · nada importado`, `Falhou`) with the reason.
- **Budget panel:** pages used today against the daily limit, with the share reserved for re-checks (40 %), and queue size.
- **Portal switches:** one per portal, Admin only.
- States: no runs yet; a degraded run with its fill-rate drop ("preço: 33 % contra média de 100 %").

### BO33 Fila de oferta (`bo/oferta/fila`) and BO34 Anúncio indexado (`bo/oferta/[id]`)

- **BO33, the queue:**
  - tabs `Para revisar`, `Aprovados`, `No ar`, `Fora do ar`, `Internos`;
  - each row shows the listing, the agency, the quality score with its alert chips (preço fora da curva, possível duplicado, CRECI-J não confirmado, rua com baixa confiança, foto principal descartada), the street match confidence, and last seen at source;
  - batch approve.
- **BO34, the listing:**
  - every field next to its source snippet and the parser that read it;
  - photo strip with each photo's status (usada / descartada: marca d'água de portal, rosto, duplicada);
  - quality components;
  - events timeline;
  - actions: aprovar, corrigir campo, unir duplicado, tirar do ar, remover, suprimir imobiliária (Admin);
  - "corrigir campo" always shows the original value and needs a reason.
- **BO6 Moderação** gets an "Indexados" tab linking to BO33.

### Public: M1 card, M2/M3 property variant, M4 street listing, A3 removal (desktop + mobile)

- **M1:** the existing listing card with:
  - the "Imóvel indexado" badge;
  - the photo-origin label;
  - agency name + CRECI-J;
  - "Informações coletadas em dd/MM/yyyy".
- **M2/M3:** see §3.3. The contact form on an indexed listing:
  - says before sending that the request goes to "um corretor parceiro da Casvitta que atende esta rua", which may not be the listing agency;
  - has two consents, unchecked by default: being contacted about properties, and sharing with a partner broker;
  - makes no response-time promise.
  - **Confirmation** says: "Recebemos seu pedido. Quando um corretor parceiro assumir, ele fala com você pelo WhatsApp. Se em 30 dias nenhum parceiro puder atender, avisamos você."
  - **States:** "já pediu" (same listing within 7 days), validation errors, sending failed.
- **M4:** the street and neighborhood sale/rent pages become one mixed list with:
  - a counter line ("23 imóveis · 9 de corretores Casvitta");
  - the filter "Só imóveis de corretores Casvitta";
  - Destaques in their own slots, labeled "Patrocinado";
  - an empty state.
- **A3 `/remover-imoveis`:** an agency asks for removal, with the form and its confirmation. The promise is that all its listings leave within 24 h, permanently. Also draw the variant opened from an e-mailed token link.

### BO37 Leads do marketplace (`bo/leads`), BO38 Usuários (`bo/usuarios`, `bo/usuarios/[id]`), BO36 tab "Oferta e leads" in `bo/prospeccao/[id]`

- **BO37:**
  - **List:** listing snapshot (what the buyer saw), buyer (masked), timeframe, origin page, status (`Não monetizado`, `Ofertado`, `Vendido`, `Entregue`, `Expirado`, `Retirado`), listing agency, days to expiry.
  - **Header:** totals and "Valor potencial · Estimativa" (§3.5).
  - **"Ofertar a…"** is shown disabled, with the note "Aguardando parecer jurídico".
  - **Roles:** contact reveal for admin and commercial, with a reason, audited; finance sees counts only.
- **BO38:**
  - **List:** marketplace consumers, masked, with their inquiries and consents (purpose, text shown, date, revoked).
  - **Admin actions:** data export and deletion.
- **BO36:**
  - the agency's indexed listings and its unmonetized leads in the last 60 days;
  - "Proposta pronta para revisar" once it passes 5;
  - the proposal draft preview with counts only;
  - send by e-mail after approval.

### A1 proposal page (`/para-imobiliarias/proposta/[token]`) and A4 claim flow (`/para-imobiliarias/reivindicar`), desktop + mobile

- **A1:** counts and demand profile only. That means requests received on its listings, streets, types, price bands, and timeframes. No buyer data. Plans come from the catalog (§3.4). Not indexed by search engines.
- **A4:** five steps, then a done state:
  1. sign in;
  2. CRECI-J + CNPJ, sent to staff review;
  3. plan from the catalog;
  4. feed URL test (ok / formato não reconhecido / inacessível);
  5. review matched listings.
  Done: "N pedidos entregues no seu CRM".

### BO39 Analytics de anúncios (`bo/oferta/analytics`)

- **Per listing:**
  - pessoas que viram;
  - cliques;
  - pedidos de contato;
  - adjusted rates, shown as "taxa ajustada";
  - the ordering score with its parts.
  Client and indexed listings are side by side under one score.
- **Suggestions list:** subir, descer, revisar, remover. Each shows the numbers behind it and has accept/ignore. Accepting "remover" on a client listing only notifies staff.
- **Limits:** Destaques are excluded from the rates and say so. Finance sees counts only.

## 6. Also export (already drawn, missing in the repo)

- the updated `06-listing-moderation`, with the Indexados tab;
- the updated `00-routines-map`, which needs the new routines:
  - Search Console sync, daily 06h20;
  - crawl-inbox import, every 30 min;
  - inbox purge, daily;
  - re-check of live indexed listings, every ≤ 72 h;
  - lead expiry, daily.

## 7. Export names

- `docs/mockups/supply/`:
  - `M1-card-indexado`;
  - `M2-imovel-indexado-desktop`, `-mobile`, `-estados`;
  - `M3-contato-desktop`, `-estados`;
  - `M4-rua-listagem-desktop`, `-mobile`, `-estados`;
  - `A1-proposta-desktop`, `-mobile`, `-estados`;
  - `A3-remover`;
  - `A4-reivindicar`.
- `docs/mockups/backoffice/`:
  - `32-target-streets`, `33-supply-queue`, `34-indexed-listing`, `35-sources-runs`, `32-35-states`;
  - `36-agency-360-supply`, `37-marketplace-leads`, `38-users`, `39-listing-analytics`, `36-39-states`.

Each export is a `.png` and a `.html` with the same name. Do not export A2.

**If you can only do part of this now, export BO32 and its states first.** Its backend is live; the rest follow in the order above.
