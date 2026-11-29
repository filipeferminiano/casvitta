# Handoff — Broker prospecting CRM (BO17–BO22): designs done, build prompt to write

Paste the block below into the session that wrote `PROMPT_DESIGN_BROKER_PROSPECTING.md`. That session reviews the designs against its own brief, then writes the Claude Code build prompt.

---

```
The designs for the broker prospecting CRM (BO17–BO22) are done. Your job: (1) review them against your brief, (2) write docs/prompts/PROMPT_PROSPECTING_BUILD.md for Claude Code, adapted to what was actually designed and to the repo as it is today.

## Where the designs are
- Design canvas: https://claude.ai/artifact/V1J75c3i7A6zDBkHhMzKVK. They are on page "Backoffice", section "Prospecção de corretores (staff) · BO17–BO22", below BO1–BO16.
- Repo (PNG + HTML, same names): docs/mockups/backoffice/
  - 17-prospecting-queue · 17-prospecting-queue-states
  - 18-prospect-360 · 18-prospect-360-states
  - 19-prospecting-message · 19-prospecting-batch-approval · 19-prospecting-message-states
  - 20-prospecting-funnel · 20-prospecting-funnel-early
  - 21-prospecting-import · 21-prospecting-import-states
  - 22-claude-access · 22-claude-access-states
- The README in that folder lists them. Your brief is docs (project) PROMPT_DESIGN_BROKER_PROSPECTING.md.

## What each screen contains
- Sidebar (all screens): new section "Prospecção" (Fila with a yellow count of replies waiting, Funil, Importação) between "Marketplace e SaaS" and "Sucesso do corretor". "Configurações" holds "Equipe e auditoria" and "Acesso do Claude". The footer shows the signed-in staff member and their role.
- BO17 Fila:
  - Day line ("24 na fila de Fechar agora · 12 respostas para tratar · 31 de 50 envios usados") and the Meus/Todos filter.
  - NeedsYouStrip with 3 items: replies, tasks due, matches to review.
  - QuadrantTabs with counts 142 / 486 / 1.903 / 8.705 (= 11.236) and the play line.
  - Filters, including a "Mostrar grupo de controle" toggle and a name/CRECI search.
  - Table sorted by Prioridade = P×E/100: name + CRECI badge + agency, PF/PJ, bairros (2 + "+n"), anúncios, ScorePair, prioridade, último contato, próximo passo, owner.
  - WhyHereTooltip with the 3 top drivers and the model version.
  - Right detail panel: ScorePair, masked phone, status, last 3 events, next task, actions.
  - Bulk actions: "Atribuir responsável" and "Mover para Estacionar".
  - States: no base, zero matches, loading, scores not updated (works with yesterday's scores), role Leitura (actions hidden).
- BO18 Corretor 360 (Marina Okada):
  - Header with masked phone and e-mail and "Revelar".
  - P breakdown: 6 components; points = weight × percentile, summing to 82.
  - E: E0 = 64 with its 5 inputs; E1 event table with points after decay (76); blend line "E = 40% E0 + 60% E1 (2 contatos) = 71"; model version and score timestamp.
  - Enrichment table by source with confidence; the row at 0,66 has Confirmar / Não é esta pessoa.
  - Timeline with actor badges: via Claude, Automação, staff, Modelo. The AI reply classification has "Corrigir".
  - Side column: tasks, notes, and region inventory gap (our stock vs searches per month).
  - States: new (E = E0 only), low-confidence banner, suppressed after SAIR (message action hidden), converted (links to BO2/BO13), control group.
- BO19 Mensagem:
  - Sheet over the queue: TemplatePicker with Meta status; draft whose variables carry a source tooltip; "Feito por IA" on the opening line; WhatsApp preview with the SAIR line; GuardrailChecklist; "Rascunho criado via Claude por Filipe às 13:02".
  - Batch approval page grouped by template, with a totals bar ("18 prontos · 3 bloqueados · usa 18 dos 19 envios restantes hoje") and the Admin rule for batches over 20.
  - States: blocked by the 72 h rule (says when it frees up), outside hours ("Agendar para 8h"), template in Meta review, sent (toast + timeline).
- BO20 Funil e experimento:
  - Six StatTiles; cost per activated is "Liga depois".
  - Funnel per quadrant plus control: contacted 128 + 402 + 1.188 + 208 + 214 = 2.140.
  - HypothesisCards: H1 in collection 214/300, H2 confirmed 2,4× [1,7; 3,3], H3 rejected AUC 0,56 [0,51; 0,61], with the yellow banner from the brief.
  - LiftTable model × control with CIs (activation lift inconclusive), CohortHeatTable in ink shades, and model info.
  - Early-sample version: "Amostra insuficiente", CIs hidden.
- BO21 Importação:
  - Main screen is step 3 Revisão: 18.420 lines, 11.236 valid, 312 invalid CRECI, 4.908 outside SP, 1.771 inactive, 193 duplicates; DuplicateCompare with Mesclar / Manter existente / Criar novo; PF→PJ link suggestions.
  - States: file (source + LGPD line), column mapping with a missing required field, importing + enrichment progress, failure with "Retomar".
- BO22 Acesso do Claude (Admin):
  - Connection card with the MCP URL (placeholder https://admin.casvitta.com.br/mcp) and connected people.
  - 13 tools with type and mode. Envio can never be Ativo; crm_import_creci is off.
  - LimitsForm and McpActivityTable, with the blocked row in red.
  - States: not connected (3 steps), non-Admin read-only.

## Choices I made that you should confirm or reverse
1. The brief says both "31 de 50 envios disponíveis" and "usa 18 dos 19 restantes". I used 31 used, 19 left.
2. The E1 table has a row "Proximidade da demo +11,5" that is NOT in your event list. Either define it or remove it from 18-prospect-360.
3. The funnel shows 208 contacts in Estacionar. Your brief says Estacionar gets no active contact. Decide whether those are self-service sign-ups (then relabel) or fix the sample.
4. Quadrant pills use green / yellow / blue / ink. Blue on "Autoatendimento" breaks "blue only for action"; consider ink-100 or blue-50 only on actions.
5. Extra screens beyond the brief: a separate batch-approval page and an early-sample funnel.
6. The MCP URL and the 3 connection steps are placeholders. Confirm the auth model (staff sign-in through OAuth, acting as that staff member).
7. Roles: the repo has StaffRole admin, operations, commercial, finance, read_only. The designs cover only Comercial, Leitura (read_only) and Admin. Define what operations and finance see.

## Repo facts the build prompt must use (checked 25/11/2026)
- Stack: Next.js (apps/web) + FastAPI (apps/api), PostgreSQL with Alembic migrations. Not Supabase: drop the old handoff's Supabase assumptions.
- Staff auth, allowlist, roles and permissions: apps/api/app/domains/staff (StaffRole, ROLE_PERMISSIONS). Audit log and backoffice host already exist (BO8).
- Domains present: accounts, activity, alerts, appointments, backoffice, billing, contacts, conversations, interest, leads, listings, market_data, pages, properties, seo, staff.
  - contacts, conversations and appointments are the BROKER-side CRM (PROMPT_CRM_BUILD). Prospects are Casvitta's own pre-signup records: a separate staff-side domain (e.g. app/domains/prospecting), never mixed with brokers' contacts.
  - On sign-up, hand off to CRECI verification (BO2) and broker success (BO11–BO15).
- Billing through Stripe now exists (commits 85678d7, 049f03f). Prospecting needs none; "custo por corretor ativado" stays "Liga depois" until costs are recorded.
- Outreach goes from Casvitta's own WhatsApp Business number (Cloud API, company templates), not a broker's number. The Meta categories (marketing / utility) and template approval states drive BO19.

## What to write: docs/prompts/PROMPT_PROSPECTING_BUILD.md
Same format as docs/prompts/PROMPT_BACKOFFICE_BUILD.md: a paste-ready block. Read CLAUDE.md, DESIGN_SYSTEM.md and the mockups first; plan first and wait for "go"; small commits; `make check`. Cover at least:
- Data model:
  - prospects (CRECI, PF/PJ, PJ link, bairros, status, owner, suppression with reason and date);
  - enrichment records per source with confidence and collected_at;
  - versioned scores (P components, E0 inputs, E1 events with decay, blend, model version);
  - prospect events and tasks;
  - outreach messages with template, variables + sources, approval actor, send log;
  - limits; holdout assignment;
  - hypotheses with pre-registered rules and results;
  - import jobs with resume.
- Jobs: nightly enrichment and scoring with an idempotent backfill. The "scores not updated" state must be real (last_scored_at).
- Guardrails enforced server-side at send time: opt-out, 72 h per broker, 8h–20h, 50 per day, batch > 20 needs Admin, approved template. Return the blocking rule and when it frees up.
- LGPD: masked contacts; reveal is a permission plus a reason, audited; legitimate-interest note on import; SAIR suppresses permanently.
- MCP server: tools exactly as in 22-claude-access.
  - Per-tool mode stored and enforced.
  - Envio tools always create a pending approval, never a send.
  - The tool acts as the signed-in staff member, with role checks.
  - Every call goes to the audit log and to the McpActivity feed.
- Experiment:
  - 10% holdout assigned at import, deterministic.
  - The 300-contact evaluation for H1–H3.
  - CIs (state the method).
  - H3 rejection switches ordering to reach-only (a config flag, audited).
- Tests: API rules above, scoring math on fixtures (Marina = P 82 / E 71), import dedup, MCP permission modes, the role variants. Playwright: import → queue → draft via MCP → approve → send blocked by a rule → reply → 360 timeline.
- Milestones: PRO-1 data + import (BO21) → PRO-2 scoring + queue + 360 (BO17/18) → PRO-3 messaging + approval (BO19) → PRO-4 MCP (BO22) → PRO-5 funnel + experiment (BO20).

When you finish: save the prompt to the repo (docs/prompts/PROMPT_PROSPECTING_BUILD.md) and to the Casvitta project docs. List the decisions above that you changed. If a design change is needed, list it per screen so it can be adjusted in the canvas.
```
