# Mockups — internal backoffice

Approved designs from the Casvitta design canvas (page "Backoffice"), desktop 1440 px (the routines map is 1840 px), as `.png` and `.html`. Same rules as `docs/mockups/README.md`. Numbers and names are demo data; the "DADOS REAIS HOJE" / "LIGA DEPOIS" tags say which screens have data in the database today.

| File | Screen | Data today |
|---|---|---|
| `00-routines-map` | The team's seven routines and where each lands in the product | — |
| `01-overview` | BO1 · Visão geral | partial |
| `02-creci-verification` | BO2 · Verificação de CRECI | real (`/admin/brokers`) |
| `03-leads-intake` | BO3 · Captações | real (interest signups, property alerts) |
| `04-accounts` | BO4 · Corretores e imobiliárias | later |
| `05-account-360` | BO5 · Conta (visão 360) | later |
| `06-listing-moderation` | BO6 · Moderação de anúncios | later |
| `07-revenue` | BO7 · Receita (SaaS, anúncios, comissões em breve) | later; plan names follow the config catalog |
| `08-team-audit` | BO8 · Equipe, papéis e auditoria | audit real; staff accounts new |

Build prompt: `docs/prompts/PROMPT_BACKOFFICE_BUILD.md`.

## CRM, agents and broker success (added)

| File | Screen | Data today |
|---|---|---|
| `09-crm-messaging-compliance` | BC0 · What changes in the backoffice with CRM + messaging (consent, Meta quality, conversation access) | later |
| `10-agent-quality` | AG8 · Agent quality per account + global AI rules | later |
| `11-broker-activation-maturity` | BM1 · Onboarding funnel, maturity levels, weekly cohort retention | later |
| `12-brokers-list` | BM2 · Brokers: level, score, 8-week activity, signal, suggested next step | later |
| `13-broker-360` | BM3 · Broker 360: checklist, module usage, signals, next steps, CS contact log | later |
| `14-activation-playbooks` | BM4 · Activation playbooks with holdout and confidence intervals | later |
| `15-maturity-method` | BM5 · How level, score and activity are defined | — |
| `16-network-tests-adoption` | PS9 · Network message tests, guardrails, adoption of alerts/signs/owner reports | later |

Build prompt for these: `docs/prompts/PROMPT_CRM_BUILD.md`.

## Broker prospecting CRM (staff) — BO17–BO22 (added)

Staff-side prospecting of brokers and agencies from the CRECI base (Casvitta's own pre-signup records, not the brokers' CRM). Design brief: project doc PROMPT_DESIGN_BROKER_PROSPECTING.md. Handoff for the build prompt: `docs/prompts/HANDOFF_PROSPECTING_DESIGN.md`.

| File | Screen | Data today |
|---|---|---|
| `17-prospecting-queue` · `-states` | BO17 · Fila (quadrant tabs, P × E priority, detail panel) + empty, zero matches, loading, stale scores, role Leitura, components | later |
| `18-prospect-360` · `-states` | BO18 · Corretor 360 (score breakdown, enrichment, timeline) + new, low confidence, suppressed, converted, control group | later |
| `19-prospecting-message` · `19-prospecting-batch-approval` · `-states` | BO19 · Draft and approval (template, variable sources, guardrails) + batch approval + blocked, outside hours, template in review, sent | later |
| `20-prospecting-funnel` · `20-prospecting-funnel-early` | BO20 · Funnel by quadrant, pre-registered hypotheses, model × control, cohorts; early-sample state | later |
| `21-prospecting-import` · `-states` | BO21 · CRECI import (review step) + file, column errors, running, failed/resume | later |
| `22-claude-access` · `-states` | BO22 · Claude access through MCP (tools, modes, limits, activity) + not connected, non-Admin | later |
| `23-bank-listings` · `-readonly` · `-states` | BO23 · Imóveis de bancos (CAIXA): saúde da execução, contagens, qualidade em SP, tabela; nunca rodou, falhou (count_jump), bloqueado (403), formato mudou, só leitura | later |

## Travel affiliate operation (staff) — BO24–BO30 (added)

Backoffice for Casvitta Viagens' partner/affiliate program. Read the operating model first: `docs/mockups/travel/00-overview/affiliate-operations` (rhythm, roles, KPIs, fixed rules). Build prompt: `docs/prompts/PROMPT_TRAVEL_BUILD.md` §5b. Numbers, partners and dates (April 2027) are demo values.

| File | Screen | Data today |
|---|---|---|
| `24-affiliates-overview` | BO24 · Afiliados · visão geral: estimated / approved / received (never summed), RPM, EPC, match rate, table by placement, by partner, commission states, alerts | later |
| `25-affiliate-partners` | BO25 · Parceiros: programs, commission, cookie, price API, terms, activation checklist, LinkTester | later |
| `26-affiliate-placements` | BO26 · Posicionamentos: switches, A/B test (AbResult), kill rule, locked fixed rules (RuleLock), weekly suggestion | later |
| `27-affiliate-reconciliation` · `27b-affiliate-unmatched` | BO27 · Conciliação: import runs, pending aging, conversions (pending → approved → paid / reversed), unmatched with reasons and manual match | later |
| `28-affiliate-payouts` | BO28 · Recebimentos (role Financeiro): approved × received per network, FX, minimum, differences, invoice, month close | later |
| `29-affiliate-health` | BO29 · Saúde e regras (role Administrador): deeplink tests, price APIs, rule audit with automatic hide, global kill switch | later |
| `30-trip-reminders` | BO30 · Lembretes de viagem: opt-in, Meta templates per stage, SAIR rate, fixed rules, preview | later |
| `24-30-affiliate-states` | States and components: no partners, import failed, paused partner, reversal, A/B insufficient, Financeiro locked, terms forbid price, second approval; LinkTester, AbResult, RuleLock, MoneyStateBar | — |
