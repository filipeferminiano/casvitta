# Where the implementation deliberately differs from the mockups

The mockups are the visual target; CLAUDE.md and DESIGN_SYSTEM.md win on conflicts. Decided:

| Mockup                                                               | Implementation                                                                                                                | Why                                                                              |
| -------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------- |
| "Ads Studio" as a label (nav, cards, titles, "Ativar Ads Studio")    | "Anúncios" everywhere in the UI and in URLs (`/anuncios/...`)                                                                 | "Ads Studio" is an internal name only                                            |
| Budget presets R$ 15 / 25 / 40                                       | Suggestions R$ 20 / 30 (recomendado) / 50 plus a free amount, minimum R$ 20/day; max spend follows (R$ 30 × 14 dias = R$ 420) | Minimum daily budget is R$ 20, chosen freely by the client                       |
| Times as `14:03`                                                     | `14h03` (and `14h` on the hour)                                                                                               | Time format rule, chat included                                                  |
| Dashboard at `/app`, store at `/app/loja`, landing at `/landing/...` | Dashboard at `/inicio`, store at `/modulos` on `app.` host; landing pages on `{slug}.` subdomains                             | Routes already established in Milestone 0                                        |
| Chat bubbles: lead dark on the right, AI/broker white on the left    | Lead white on the left (radius 4/10/10/10); outgoing (AI or broker) `ink-900` on the right (radius 10/4/10/10)                | DESIGN_SYSTEM §6 ChatThread                                                      |
| "Sugestão" badge on AI suggestions (lead detail)                     | "Feito por IA" badge                                                                                                          | Every AI-generated text carries "Feito por IA" (CLAUDE.md §4.3)                  |
| Buyer chat: first AI message has no self-introduction (25)           | "Sou o assistente virtual da Ana Ribeiro" in the first message                                                                | CLAUDE.md §4.3                                                                   |
| "Assistente com IA" badge on the Q&A box (13)                        | "Feito por IA"                                                                                                                | CLAUDE.md §4.3                                                                   |
| "Ads Studio" in "O que vem no plano" (54) and the signup steps (55)  | "Anúncios"                                                                                                                    | "Ads Studio" is an internal name only                                            |
| Featured listings include the Perdizes apartment (51, 53)            | Perdizes (Rua Cardoso de Almeida) is left out of the marketplace                                                              | It has no owner authorization; nothing is published without one (CLAUDE.md §4.2) |
| Investor example card without a broker (58)                          | Card shows the broker name and CRECI                                                                                          | Every published listing shows the responsible broker's CRECI (CLAUDE.md §4.1)    |

## Known differences from Milestone 0.5 (mock data)

Screens are compared in `docs/mockups/_impl/` (`pnpm screens:capture`). These differences remain on purpose:

- **One demo clock.** The mockups are snapshots from different days (Door 1 shows 5–14/11, Door 2 shows 16/11). The data layer pins the clock to Monday 16/11/2026 10h13, so relative times are derived from it. Stored snapshots keep the mockup numbers (campaign "7 dias no ar", week-1 report). Consequences:
  - 14 · the new-lead alert shows the newest lead (Lucas F., há 8 min), not Marcos T.
  - 15 · Marcos is already past qualification, so the title reads "A IA está atendendo Marcos".
  - 21 · the phone lead page shows Marcos at his current stage (Proposta); the simulation uses his proposal (R$ 6.349), not the asking price (R$ 6.563).
  - 25 · the assistant offers the next free Saturday (21/11), not 14/11.
- **Derived counts.** 15 background leads (fictitious names, `is_demo`) fill the funnel to the mockups' 23 (6/5/5/4/1/2); one extra confirmed visit (Sat 21/11) makes "6 visitas, 4 confirmadas" true.
- **Inbox (33, 36).** Tabs filter for real and start on "Todas"; the list is sorted by "precisa de você", then most recent.
- **Agenda (16).** Thursday's visit shows the lead's name ("Vanessa C. · Casa Saúde").
- **Module store (04).** Only the store half is a screen; the information-architecture half is documentation.
- **Slides (40, 41, 42).** The sales-deck chrome is dropped; the page inside the browser frame is the route. The "[QR]" on 40 becomes an "Agende sua visita" button.
- **Photos.** Blueprint-grid placeholders stand in for property photos until storage exists.
- **Cross-host demo state.** The mock store lives in each host's sessionStorage, so a visit booked on `localhost` (buyer chat) does not show on `app.localhost`. The API in Milestone 1 removes this.

## Known differences from Milestone 0.6 (public site, 51–61)

Compared in `docs/mockups/_impl/51-*.png` … `61-*.png`.

- **Demo inventory.** Search results (53) and the home (51/52) also show listings from two fictitious brokers (Bruno Lima, CRECI-SP 111.111-F; Camila Prado, CRECI-SP 222.222-F), all `is_demo`. Ana's Broker OS data is unchanged.
- **Content width.** Public pages use the same container as the header (max 1280 px with 80 px side padding), so on a 1440 px screen the content is narrower than in the mockups and long titles wrap one line earlier (54, 56, 57, 58, 59).
- **Form placeholders (56, 57, 59).** The mockups show sample values ("04010-100", "Paulo Mendes", "R$ 700.000") with a "Dados de exemplo · demonstrativo" note. The forms start empty with format placeholders, so the note is dropped.
- **Agency OS and rental admin waitlists (54, 58).** "Quero ser avisado do Agency OS" and "Avise-me da administração de aluguel" open an inline form (name, WhatsApp, consent) instead of being a single click; signups need a phone and a consent (CLAUDE.md §4.8, §4.11).
- **Choice chips (58, 59, 60).** Selectable chips use the design-system ChoiceChips (rounded rectangles, 44 px targets) instead of the mockups' small pills.
- **Auction header on phones (60, 61).** The minimal header shows "Dúvidas? WhatsApp" (a link) instead of the "LEILÕES" label; the "Demonstrativo" badge on 61 sits above the check icon, not in the header, and only appears for `?demo=1` (real submissions show the visitor's own criteria).
- **Footer on auction pages (60, 61).** The full site footer is kept on phones (the mockups show a compact one), so the legal line and CRECI-J stay visible everywhere.
- **Not built here.** No consent banner: `track()` stays a no-op until analytics consent exists. `/favoritos`, `/minhas-visitas`, `/sobre`, `/privacidade` and `/termos` are placeholders.

## Real accounts (app on the database, phase 1, Nov 2026)

- **Sign-up and sign-in by email link (55, /entrar).** The mockups ask for a phone number and a 6-digit SMS code. The account step now asks for name and email and sends a single-use link (15 minutes) through Resend's free tier; SMS needs a paid provider. The phone stays in the signup as the WhatsApp step. Demo mode shows "Abrir o link (demonstração)" instead of sending an email. Product decision, 20/11/2026.
- **Link confirmation page.** `/entrar/confirmar` has no mockup: it confirms the link from the URL fragment, then continues the signup (`/cadastro/creci`) or opens the app (`app.` host, via a one-time handoff code).
- **"Sair".** The side nav and Configurações gain a sign-out button (not in the mockups).

## Audience landing pages (landing-pages/01–03, Nov 2026)

Compared in `docs/mockups/_impl/landing-pages/` (`pnpm screens:capture landing-pages`).

- **"Demonstrativo" moves from the header to the pictures.** The mockups show the badge in the header to mark the whole board; the pages instead put it under every product picture and listing example ("Demonstrativo · Exemplo ilustrativo"), because those carry example numbers (DESIGN_SYSTEM §5). Each picture is one `role="img"` with an "Exemplo ilustrativo: …" label.
- **Owner start form has a second step.** The mockup form only asks finalidade, tipo and cidade; an interest signup needs a name, a WhatsApp and the contact consent (CLAUDE.md §4.8), so "Anunciar meu imóvel" opens a second step in the same card. Pack buttons ("Anunciar por 30/90 dias") open the same form with the period chosen. Nothing is charged or published; the confirmation says "Recebemos. Vamos te chamar no WhatsApp para concluir o anúncio." The broker-matching request (mockup 56) moved to `/anunciar-imovel/corretor`, linked as "Prefiro a ajuda de um corretor".
- **Forms start empty.** "São Paulo, SP" (owner city), "6–15" (team size) and the other sample values become placeholders or no selection, as on 56–59.
- **Header.** The mockups give these pages their own 3-link header (proprietários, corretores, imobiliárias). They keep the site header instead, like every other public page: its menus already reach all three (Vender › "Anunciar meu imóvel"; Para profissionais › "Planos para corretores", "Imobiliárias"). The footer is the existing `SiteFooter`, not the mockups' three-column footer.
- **Numbered steps.** Owners "Como funciona" and agencies "Migração" use the shared `NumberedSteps` ("1", "2", "3" in the display face) instead of "01" in mono; the brokers flow keeps "01–04" with its small pictures.
- **"Falar com a equipe" (Operação maior)** scrolls to the demo form instead of a separate contact path.
- **Replaced pages.** `/para-corretores` (mockup 54: AI ads, the R$ 1.497 comparison and the Agency OS waitlist) is replaced by the brokers page; its `_impl/54` screenshot is removed. The old Agency OS waitlist (`agency` signups) is gone; existing rows stay.

## Site link structure (Nov 2026)

Every public page type is reachable from the home within a fixed number of clicks (checked by `apps/web/e2e/site-links.spec.ts`): sections at 1 click, neighborhood pages at 2, street, building, valuation and financing pages at 3. Before this the market-data pages were reachable only through the sitemap.

- **Header (51–53).** Adds "Para imobiliárias"; "Começar como corretor" opens `/para-corretores` (plan first, then signup) instead of the signup.
- **Footer.** New column "Preços e ferramentas" (Preço do m² em São Paulo, Quanto vale meu imóvel, Calculadora de ITBI, Simular financiamento); "Anunciar com um corretor" under "Para você". The simulator link moved from "Para você" to the new column.
- **Home (51, 52).** A "Preços e ferramentas" link row under the financing simulator; not in the mockups.
- **Property page (13).** The breadcrumb is a real trail ("Comprar › São Paulo › Vila Mariana › Apartamento"): the neighborhood opens its listings page when one is published (else the search filtered by it), and rentals start with "Alugar".
- **Audience pages (landing-pages/01–03).** A visible "Início › page" breadcrumb above the hero; the owners form also links to "Quanto vale meu imóvel?".

## CRM, plan catalog and Destaques (Nov 2026)

- **One catalog (CRM-0).** Plans, limits, features, add-ons, Destaques and owner packages live in `apps/api/app/core/catalog.py`; the web reads the generated `packages/config/catalog.json`. It replaces the R$ 197/397 code plans, the R$ 99/299/499 landing offer and the Bio/Social ladder of `PROMPT_SOCIAL_BUILD` §5 (free plan: 5 active properties, not 10; custom domain from Automação, not Social).
- **Annual prices hidden (00-prices-hypotheses, 02-brokers).** The mockups show "Anual · 2 meses grátis". CLAUDE.md forbids presenting a price as a discount, so the annual per-month prices are in the catalog but not rendered until the owner confirms (`SHOW_ANNUAL_PRICES=false`).
- **No self-service plan change.** Billing is not wired: signup and upgrades create a plan request; the Casvitta team assigns the plan in the backoffice (Contas → "Pedidos de plano e pacotes"), audited. Every account starts on Grátis.
- **"WhatsApp oficial conectado" (00-prices-hypotheses).** WhatsApp is connected by the Casvitta team through Evolution API (product decision, 21/11/2026), not the official Cloud API and not self-service: the row reads "WhatsApp conectado pela equipe Casvitta". The note "Responder um cliente dentro de 24 horas não é cobrado" is out of date for the official API too (Meta charges service and utility messages in the window since 01/10/2026) and is not shown.
- **Pipeline stages are configurable** (CRM 03), with Novo → Em conversa → Visita marcada → Proposta → Fechado / Perdido as defaults; CLAUDE.md §5 listed a fixed `leads.stage` enum.
- **"5 photos" to publish (CRM 04)** is a configurable gate on top of CLAUDE.md rules 1–2.
- **Destaques seal.** "Destaque pago" → "Patrocinado"; it appears only in search slots (max 2 per page), never on the home, property page or broker page, and never from an Anúncios (Meta/Google) campaign.

## Brokers page and prices page (landing-pages/02-brokers and 00-prices-hypotheses, CRM release, Nov 2026)

Compared in `docs/mockups/_impl/landing-pages/` (`pnpm screens:capture landing-pages`). Every price, limit, add-on and package comes from the plan catalog; `prices.test.tsx` renders the pages with a catalog where every value differs from the real one.

- **Prices page at `/precos`.** Linked from the brokers and agencies pages, "Para profissionais › Preços e limites dos planos", the footer, the site map, the sitemap and llms.txt. No mobile mockup: on phones the table becomes one card per plan, grouped by section. "Alertas de busca salva" (a catalog feature) is an extra row under "Assistente de IA".
- **WhatsApp copy.** Besides the table row (see "CRM, plan catalog and Destaques"), the extras box says "A conexão é feita pela equipe Casvitta; não há cobrança por mensagem da Meta" and the FAQ "Quanto custa o WhatsApp?" says the connection is done by the team, from the first plan that includes it, with no Meta charge per message. The automations picture says "WhatsApp · na véspera, às 18h" instead of "modelo aprovado".
- **No "para sempre".** The Grátis card reads "sem cartão de crédito"; the hero line is "Plano Grátis com 5 imóveis · sem cartão de crédito · planos pagos a partir de R$ 49/mês" and the FAQ answer drops "sem prazo".
- **Paid plans are requests.** "Escolher {plano}" opens `/cadastro/conta?plano={key}`; a line under the cards says the team confirms within 1 business day and nothing is charged before. "Falar com a gente" (Imobiliária) opens the agencies demo form.
- **Pro card.** The mockup lists "Segmentos e relatórios por origem" under Pro; the catalog has segments from Automação, so the Pro card says "Relatórios por origem".
- **Demo persona.** The pictures use Ana Ribeiro (CLAUDE.md §6) instead of Mariana Alves; listing examples are the Vila Mariana and Pinheiros ones of the other audience pages.
- **Header** as on the other audience pages: the site header, not the mockup's 3-link header.
- **Agencies page (03).** The Essencial / Equipe / Operação maior table is replaced by one Imobiliária card from the catalog (from R$ 499, users included + price per extra user, active-property limit, what it adds to Pro), the extras box and a link to `/precos`. "Operação maior · sob consulta" becomes the line "Mais de 1.000 imóveis ou uma equipe maior? Fale com a gente na demonstração…". The FAQ "Como escolho o plano?" becomes "Como funciona o plano Imobiliária?".

## Casvitta Social, SOC-1a (onboarding and the broker page)

- **CRECI gate on the page.** Mockup social/10 says the page publishes before the CRECI check. CLAUDE.md rule 1 wins: the broker can publish, but `{slug}.casvitta.com.br` opens to visitors only after staff verify the CRECI (`PAGE_REQUIRES_VERIFIED_CRECI=true`; set it to false to follow the mockup). Properties always need the verified CRECI and the staff-checked owner authorization.
- **No plan step in the signup** while the `social` area is live: account → CRECI → WhatsApp → the page onboarding in the app (steps 2–9 of social/10). A `?plano=` link still records a plan request.
- **Free plan line** reads the catalog ("até 5 imóveis ativos"), not "até 10".
- **Not in SOC-1a:** Vi no Instagram, Seleções, the finder, the owner form (the owner call to action opens WhatsApp), testimonials, slug change with redirects, custom domains, Interessados, backoffice Páginas e domínios. The print PDF is the QR code alone.

## Casvitta Social, SOC-1b (forms)

- **Interessados is a view of Contatos, not a new table.** The finder ("Pedir ajuda") and the owner form create the same person, consent, preferences and lead in "Novo" as every other door (CLAUDE.md: never duplicate data), plus a note with what the person answered. Contatos gains the chip "Interessados da página" (sources `broker_page`, `finder`, `owner_form`); owners stay apart from buyers through the existing Proprietários view.
- **Forms from Essencial.** The prompt puts them in "Social"; the catalog's `tracked_forms` feature (Essencial and up) gates them. On Grátis the owner call to action opens WhatsApp and the finder is hidden.
- **Copy without gender.** "Quer ajuda da Mariana? Ela te avisa…" becomes "Quer ajuda de Mariana? Mariana recebe suas preferências e te chama…": we do not infer the broker's gender, and nothing is sent automatically.
- **Finder steps 2, 4 and 5** are not in the mockup: bairros (from the page's regions and properties), quartos and tipo. Matching runs in the browser on the published properties; only the help request is sent.

## Casvitta Social, SOC-1b (Seleções and "Vi no Instagram")

- **New catalog feature `page_collections`** (Essencial and up), shown as a row in the prices table. The prompt's "Social" plan maps to Essencial, as with the forms.
- **Edited in Minha página**, not in a separate Coleções screen: one panel with Seleções (title + properties, reorder with buttons) and "Vi no Instagram" (post or reel link → one property, with a card text). Saved all at once.
- **Nothing is read from Instagram.** The link is stored normalized (no tracking parameters); the card shows the property photo, not the post. Only `instagram.com` post/reel links are accepted.
- **Only live properties appear.** An item whose property leaves the page (or loses its authorization check) disappears from the public page without being deleted; a selection left empty is hidden. After a downgrade the set is kept but not shown.

## Casvitta Social, SOC-1b (page address)

- **Endereço lives in Minha página** (panel "Endereço da página"), not a separate tab. Check first, then confirm.
- **Old addresses never expire and stay with the broker**, so printed QR codes and old links can't be taken over by someone else. The web answers an old address with a 308 to the new one, keeping the path and the query (`?origem=qr` is still counted). Limit: 5 old addresses per broker; going back to one of them is always allowed. Changes take up to 60 s to reach the public page (page cache).
- **Reserved:** platform words (app, admin, suporte, oficial, backoffice, contato, planos, …) and anything containing "casvitta". Signup slugs follow the same rules and skip addresses held by redirects.

## Casvitta Social, SOC-1b (backoffice Páginas e domínios)

- **Signals built now:** visitor reports ("Denunciar esta página" in the public footer, no contact data asked) and published pages whose CRECI is not verified yet. "Depoimento suspeito" and "Link externo" need features that don't exist yet (testimonials, external links); the domains table comes with custom domains.
- **Actions:** suspend (reason required, emailed to the broker, audited, closes open reports), lift a suspension (the page comes back "fora do ar" and the broker republishes), dismiss a report. "Pedir correção" is not built: there is no message channel to the broker yet other than email by hand.
- **Permission:** the existing `listings.moderate` (Admin, Operações). Every role reads the queue. No new "Suporte Social" role yet; nothing on this screen opens Interessados.

## Casvitta Social, SOC-1b (custom domains)

- **From Automação** (catalog `custom_domain`), not "Social"; agencies' one-domain-with-paths (state 9) is not built yet.
- **Certificates:** Google Certificate Manager with load balancer authorization was chosen (22/11/2026). The flow runs on a fake DNS/certificate adapter; the real adapter and the load balancer certificate map are not created yet and need the owner's OK.
- **Records:** TXT `_casvitta.<host>` with a per-domain token, and CNAME `<host>` → `CUSTOM_DOMAIN_CNAME_TARGET` (paginas.casvitta.com.br). Short names ("_casvitta.www", "www") are shown as providers ask; bare domains are refused (use www).
- **Errors during the 48 h wait** show as "Ainda não está certo" with the value found; after the wait, or once a domain was live, they become an error. A broken live domain falls back to the subdomain (never offline) and emails the broker; activation emails too. Daily check at 06h (arq cron).
- **Canonical:** the page's address becomes the domain; `{slug}.casvitta.com.br` answers 308 with path and query kept; the QR code switches to the domain. Property pages on the domain are canonical to the domain for now (the prompt's portal-canonical option waits for the SEO decision). After a downgrade the domain stops serving and is kept.

## Billing, Stripe part 1 (plan subscriptions)

- **Cards only** (decided 22/11/2026): Pix Automático is invite-only for Brazilian Stripe accounts; boleto would mean invoices sent instead of automatic charges. Checkout and the card/invoice screens are Stripe's own pages (pt-BR); the app has no card form.
- **Plano e uso** at `/plano` (footer menu) follows the plan part of crm/17: current plan, usage meters, plan cards, "Gerenciar pagamento", "Voltar para o Grátis". Channels (Instagram, WhatsApp, e-mail) and the Meta message costs of that mockup are not here yet. "Histórico de cobranças" is the Stripe portal.
- **Plan changes with a subscription are immediate and prorated** (the difference is charged or credited now); the old plan stays until the difference is paid. Back to Grátis is at the end of the paid period and can be undone until then.
- **Failed renewal:** the plan stays while Stripe retries ("Pagamento recusado" + email); after the last retry the workspace goes back to Grátis. The backoffice mockup's "na 3ª falha, as publicações pausam" becomes "back to Grátis, whose limits apply"; nothing is deleted.
- **With billing off** (`BILLING_ENABLED=false`, production today) the same screen sends a request to staff, as before.

## Billing, Stripe part 2 (add-ons and backoffice)

- **Add-ons** are extra items on the plan subscription, sold one package at a time from Plano e uso ("Adicionar um" / "Remover um"), only on plans that have the meter (no AI packages on Grátis/Essencial; extra users only on Imobiliária). Adding is charged now, prorated; removing is credited.
- **BO5 "Assinatura e faturas"** shows what Stripe confirmed (status, plan, packages, renewal, last payments). Invoices and receipts themselves stay on Stripe. "Enviar link de pagamento" stays off.
- **BO7 Receita** shows received this month and per month, MRR at catalog prices, declined charges and cancellations, plus subscribers and amount per catalog line. The mockup's chart is a month table for now. Stripe test-mode payments are shown apart and never counted as revenue. All invoice amounts go to the plan line (add-on units are counted separately, their share of each invoice isn't split).

## Broker prospecting CRM (backoffice BO17–BO22)

Build prompt and corrections: the PRO-1…PRO-5 brief (25/11/2026). Where the mockups differ from CLAUDE.md or from that brief, the docs win:

- **Times** follow CLAUDE.md (`13h02`, `15h`) instead of the mockups' `13:02`. Dense tables keep the backoffice's existing short date (`25/11 4h10`); banners and records use `dd/MM/yyyy`.
- **Status values in code are English** (`new`, `in_contact`, `demo_booked`, `activated`, `parked`, `suppressed`, `converted`); the screens show the Portuguese labels.
- **CRECI identity is the number plus its letter** (`214583-F`, `28115-J`), since PF and PJ numbers are separate series at CRECI-SP. Uniqueness is still by UF and number.
- **BO21 · who imports:** only Admin and Operações. The mockup shows a Comercial user on the import page; Comercial and Leitura see the history and the review, without actions.
- **BO21 · file limit 25 MB**, not 50 MB: Cloud Run refuses request bodies above 32 MB. Bigger lists are split.
- **BO21 · "Criar novo"** is only offered when the match is by CNPJ or by e-mail/phone; a line with the same CRECI as an existing record can only be merged or skipped (CRECI is unique). "Mesclar todas" and "Manter existentes" apply to the duplicates not decided yet.
- **BO21 · required columns:** nome, CRECI, situação and cidade, with "Todos são de São Paulo" to skip cidade when the list was already filtered (as in the columns-error state).
- **BO21 · a sixth bucket, "Não contatar"**, appears only when the file has people on the permanent do-not-contact list; they are never imported again.
- **BO21 · PF → PJ suggestions** use the same phone, the same company e-mail domain (free mailboxes ignored) or the same agency name. "Endereço igual" waits for an address field.
- **BO21 · importing:** the enrichment bar and "notas P e E saem às 04h10" arrive with PRO-2 (enrichment and scoring). The import runs in steps while the page is open; closing it leaves the job "Importando" and opening it again continues from the last saved line. "Baixar relatório" lists every line with its result, without contact values.
- **Sidebar:** "Prospecção" shows only the screens already built (Importação now; Fila and Funil when they exist) and only with the `prospecting` module on.
- **BO17 · control group** is listed apart ("Mostrar grupo de controle"), in its seeded random order, instead of mixed into the priority list as Patrícia Lemos is in the mockup: mixing it in would order it by score, which defeats the control.
- **BO17 · day line** has one counter per channel ("31 de 50 envios de WhatsApp usados · 19 restantes", then e-mail); both read 0 until PRO-3 sends messages. "Respostas para tratar" also starts in PRO-3 (reply triage).
- **BO17 · filters:** bairro is a text field (any neighbourhood), anúncios offers 10+/50+/100+. A fifth NeedsYouStrip card, "dados insuficientes", opens that list; those prospects have no quadrant until reviewed.
- **BO17 · "Rascunhar mensagem"** (panel and 360) arrives with PRO-3; until then the panel offers "Abrir 360" and "Criar tarefa".
- **BO18 · E0** for Marina's inputs (72, 80, 65, 70, 0) is 57,5 with the specified weights, not the mockup's 64; with the corrected events (no "Proximidade da demo") and α = 2/3 for two contacts, E ≈ 61 and the priority ≈ 50. She stays in Fechar agora. The test asserts the formula, not 71.
- **"CRECI pendente" (26/11/2026, not in the mockups):** companies loaded from the Receita CNPJ open data enter the base without a CRECI number. The queue and 360 show a dashed "CRECI pendente" chip and the queue has a CRECI filter. They are scored (so staff know whom to check first) but contacting needs a confirmed number: a website candidate confirmed with "Conferi no CRECI-SP: ativo", or the number typed after the same manual check. CRECI-SP's search keeps its CAPTCHA; nothing automates it.
- **BO18 · P and E** sit one under the other: side by side, at the 1440 px mockup width, the P table loses its points column.
- **BO18 · enrichment rows** for portals, Instagram and LinkedIn are manual entries labelled with where they were seen ("ZAP (contagem manual)"); Google keeps only the place_id (its terms forbid caching ratings and reviews), so the row says "Perfil no Google encontrado" instead of the rating.
- **BO18 · "Buscas/mês"** in "Anúncios da região" shows "Liga depois": search counts are not stored yet. "Nosso estoque" counts published marketplace listings.
- **BO18 · converted state** links to the CRECI verification queue (BO2); BO13 (broker 360) does not exist yet.
- **Owner authorization removed (26/11/2026, CLAUDE.md rule 2):** screens and steps about the owner's authorization are retired: the authorization panel and "Autorização anexada" / "Conferência da autorização" checklist items in the property form (CRM 04), the authorization blockers on the property page, the "Só imóveis com autorização" note and authorization chips in Anúncios step 1, the authorization confirmation in step 3, the BO6 "Autorizações de proprietário" queue and its moderation check. Listings go live without a staff check; public copy no longer says every listing has the owner's authorization.

- **J9/J10/J11 · leilão (28/11/2026):** `/leilao` deixa de ser só captura e vira a listagem "Imóveis da CAIXA e leilões" (mockups 62–69). O bloco "Antes de dar um lance" e o aviso por WhatsApp continuam, agora como ação secundária. Os cards e o detalhe não têm CRECI nem corretor (a CAIXA vende direto) nem fotos (termos não liberados). Decisões abertas desenhadas como variantes: ação secundária "corretor credenciado" (67, variante B), preço SFI no card (64, A = 1º e 2º, B = só o próximo) e CAIXA na busca (69, chip ou aba).

## Casvitta Viagens (docs/mockups/travel, BO24–BO30)

Owner decision (28/11/2026): no payments in this milestone. Revenue is partner commissions only; protected booking and the hosts' featured packages are deferred (docs/plans/TRAVEL_PLAN.md §0).

- **VG2 · protected booking copy removed:** the hero lead ("com reserva protegida: o anfitrião só recebe depois do check-in"), the "Reserva protegida" shortcut and the "Reserva protegida" trust card are not shown. The lead says the full price shows before you agree and the request goes to the host on WhatsApp; the trust card becomes "Antes de pagar qualquer sinal" with a link to `/viajar/seguranca`, and "Preço inteiro antes de pagar" reads "antes de combinar".
- **VG2 · search tabs:** only "Hospedagem" for now, so no tab list is drawn. The partner tabs (Voos, Carros, Passeios, Seguro viagem) and their disclosure line arrive with the partner layer (TR-D1), driven by the `placements` table.
- **VG2 · "Tudo para a viagem":** the four partner cards (Voos, Aluguel de carro, Passeios, Seguro viagem) arrive with the partner layer (TR-D1), like the tabs.
- **VG2 · trip types:** Praia, Serra e frio, Campo e ecoturismo and Cidades filter the "Destinos por região" list on the same page (`/viajar?tipo=serra`, noindex) and count destinations, not stays, until hosts list there. "Com pet" and "Para grupos" need stay filters across destinations, which no route offers; they are left out. A kind with no destination is hidden.
- **VG2 · shortcuts:** the next three peak windows from `peak_dates` (Réveillon, Carnaval 2027, Semana Santa 2027 today), then "Aceita pet" and "Pé na areia" as result filters.
- **VG2 · "Destinos em alta":** destinations with curated content, most stays first. The stays count and the nightly median appear only when real (the median needs `TRAVEL_MEDIAN_MIN_N` stays); "Hospedagens livres" in the peak table is hidden until counted.
- **VG2 · "Ver destinos"** jumps to "Destinos por região" (there is no destinations index page).
- **"Viajar" when travel is off:** without `TRAVEL_PUBLIC` (API) and the `travel` live area, the header has no "Viajar" and `/viajar` answers 404, so production does not change until launch.
- **Demo content:** Gramado, Ubatuba, Florianópolis and Porto de Galinhas carry demo regions, events and distances (is_demo, "Demonstrativo" on each card). The other destinations on the board are real reference rows without content until curated.
- **Dates:** windows are written `05–10/02/2027`, `26–29/03/2027` (same month), `03/07–01/08/2027` and `27/12/2026–02/01/2027`; the board mixes `26/03–29/03/2027`.
- **VG3 · figures:** "Mais procurado" becomes "Diária mais alta" (Casvitta knows the hosts' prices, not demand), and "De Porto Alegre ≈ 2h · 115 km" becomes the nearest airport and its distance (no travel-time data). The stays count is "de anfitriões verificados", without partners.
- **VG3 · price by month:** the median comes from the nightly rates Casvitta hosts published for the next 12 months, not "anúncios Casvitta e parceiros 2025–2026": partner prices can't be stored or aggregated (Booking.com terms) and there is no booking history yet. Below `TRAVEL_MEDIAN_MIN_N` stays a month has no value, the figure shows "—" and a line says why. Region medians follow the same threshold.
- **VG3 · "O que fazer" (tours) and the trip planner (AF2)** arrive with the partner layer (TR-D1).
- **VG3/VG4 · reviews:** no stars or "Ainda sem avaliações": reviews only come from paid protected stays, deferred with payments. Relevance is free dates, then total price.
- **VG4 · filters:** no "Reserva protegida" chip. "Todos os anunciantes" plus one chip per host kind instead of a single control; "Preço total até" offers fixed ceilings and shows only with dates (the total needs them). "Mapa por praia" uses approximate points, never the address.
- **VG4 · partner card and price-compare row** arrive with TR-D1 (never above the 3rd verified result).
- **TP2 · peak dates:** title "Réveillon em Ubatuba: hospedagens livres" (the board's "Casas para o Réveillon" needs a gendered article per date). States: Disponível; Últimas datas = free for the window with taken nights within 3 days of it; Livre a partir de dd/mm = the first free night within 21 days. No map on this page (results has it).
- **TP3 · stay page:** breadcrumbs follow the current routes (Viajar › Ubatuba › CV-U124). "Declarado pelo corretor" reads "pelo anfitrião", since any host kind declares it. The first "Antes de pagar qualquer sinal" item depends on the host: brokers get "confira o CRECI"; other hosts get "confira o código e o selo de verificação". The price box carries a small dates form (the board shows fixed dates). "Pedir reserva no WhatsApp" first asks for name, WhatsApp and consent (never pre-checked), so the request reaches the host's Conversas like listing contacts do; then the guest gets the wa.me link. Seasons list their last night ("Alta (15/12 a 28/02)"), packages their check-out day ("Réveillon (27/12 a 02/01)"). The tourism tax line shows "Não informado" when the host left it empty, and it is never added to the total.
- **Request sent (`/viajar/pedido/[codigo]`):** AF4 without payment, trip planner or reminders (TR-D1, TR-D4). It shows no guest data and is noindex and disallowed in robots.txt.
- **TP5 · safety guide:** "Autorização do proprietário para anunciar" is gone (rule 2 was removed). The checks are listed per host kind (CRECI, CNPJ + Cadastur, CNPJ, document + ownership). A condominium question was added, its answer coming from the legal statements file (STJ, 2/3, Tema 1.443 pending). The legal statements show only behind the launch flags until the owner confirms them (`apps/web/src/config/travel-legal.ts`).
- **VG9 · hosts landing:** "e pagamento protegido" is gone from the lead. In the "Duas formas de receber" table the protected column is titled "Reserva protegida · em breve" and every cell reads "em breve": no fee or payout promise while payments are deferred. Step 04 reads "Pelo WhatsApp, com o código, as datas e os hóspedes".
- **VG10 · onboarding:** the account (name, e-mail link) is the first step on casvitta.com.br (`/viajar/anunciar/cadastro`); the link continues on the app host at `/viagens/cadastro`, signed in, with the six steps. "Recebimento" shows WhatsApp requests and "Reserva protegida · Em breve". Publishing waits for the staff verification and lists what is missing. The guest preview sentence is per host kind. A manager's check is identity + CNPJ; the contract with the owners is uploaded for staff.
- **TB1/TB2/TB3 routes:** stays live under Viagens › Hospedagens (`/viagens/hospedagens/[codigo]` and `…/sincronizar`), not Imóveis › CV-… › Temporada: a host who is not a broker has no Imóveis. A broker's stay can still point at a property (`stays.property_id`).
- **TB1 · calendar:** each night shows its price (or "pacote") and what holds it, as text, never color alone: "Casvitta · VP-…" (deposit registered), "Pedido VP-… · 24 h" (accepted, not paid yet), the platform name (iCal) or "Bloqueio do anfitrião". The guest's first name is not on the calendar (it is in Pedidos). "Antecedência mínima" and the condo attachment are not editable yet.
- **TB2 · requests:** "Aceitar e enviar contrato" becomes "Aceitar e reservar as datas por 24 h". Casvitta sends no contract and no payment data (no "dados para o sinal (30%)"); the guest is told on WhatsApp and the host sends the contract. Guests show as first name + initial. The KPI strip (reservas confirmadas, ocupação, tempo de resposta) is on the Painel.
- **TB3 · iCal export:** the link is `casvitta.com.br/ical/{token}.ics` with an opaque token, not `cv-u124.ics`: a stay code is guessable. Only our own dates go out (Casvitta requests and host blocks), never the dates imported from other platforms. "Stays" (a channel manager) is not offered.
- **VG11 · dashboard:** "Reserva protegida", "Repasses" and "Avaliações" are not shown (payments deferred). Diária média comes from requests with a deposit registered; ocupação covers the next 30 days of published stays.
- **Host verification queue (no mockup):** Viagens › Anfitriões (`/anfitrioes` on the backoffice host) follows BO2: tabs Em análise, Verificados, Recusados, Todos (with counts and the nav badge); the queue lists only hosts who sent their verification, oldest first; the detail panel shows WhatsApp, CNPJ with what the Receita open data says (or that the loaded base does not cover it), Cadastur and validity, CRECI from the broker profile, each required check with Aprovar/Recusar (a refusal needs a reason the host sees), the documents, the stays and the history. Documents open in a new tab through the API and every opening is audited; there is no public URL for them. Brokers are verified in the CRECI queue. Permissions: `travel.hosts.view` (Admin, Operações, Comercial, Leitura) and `travel.hosts.verify` (Admin, Operações). The group shows with the `travel` backoffice module.
## Indexed supply (BO32–BO39, M1–M4, A1/A3/A4)

Build prompt `docs/prompts/PROMPT_SUPPLY_CRAWLER_BUILD.md` and design brief `docs/prompts/PROMPT_DESIGN_SUPPLY.md`. Where the mockups differ, the docs win:

- **BO32 · threshold** is `TARGET_MIN_IMPRESSIONS_28D`, 1 by default since 29/11/2026 (owner: any street with impressions), not the mockups' 300.
- **BO32 · Lacuna** is only "≥ the threshold in 28 days and < 3 client listings" (brief §3.6). The mockup also marks manual streets without demand (Rua Apinajés, 0 impressions) and its footnote says "(ou adicionada pela equipe)"; in code a manual street shows Lacuna only when it also has the demand.
- **BO32 · order:** paused streets go to the end, then highest priority first, as the mockup's footnote says (the API sorts that way).
- **BO32 · "Páginas que somaram"** lists our real routes (`/imoveis/{venda|aluguel}/…/{rua}`, `/rua/…`, `/preco-m2/…`); the mockup's `/rua/…/venda/apartamento` style paths don't exist.
- **Demonstrativo badge** shows only on demo records (rule 7), not on every screen as in the exports.
- **BO35 · extra columns** asked by the owner (29/11): imobiliária links to its prospect 360, plus dados estruturados (JSON-LD), sitemaps, anúncios nos portais (internal count) and anúncios coletados (SUP-3); a detail panel shows how the platform was detected, the sitemaps and the portal stock per target street. A "Plataformas dos sites" panel shows the ranking and the 70 % parser cut.
- **BO35 · source switch** is a "Desligar"/"Ligar" button that opens the reason dialog (the reason is required), not an inline toggle.
- **BO35 · portal switches** are read-only here: they are environment variables on the crawl host (`SCRAPER_PORTAL_<NAME>_ENABLED`), which holds no database credentials. Until a portal has a parser it shows "Sem parser ainda".
- **BO35 · budget panel** shows pages used today, the re-check reserve and the per-site cap; "Rechecagens feitas hoje" and "Fila" arrive with the re-check frontier (SUP-3).
