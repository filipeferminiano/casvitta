# Mockups — public data in Casvitta (IPTU register, building permits, Banco Central, GeoSampa/IBGE)

Approved designs exported from the Casvitta design canvas (page "Dados públicos"). One folder per prompt in `docs/PROMPT_DESIGN_PUBLIC_DATA.md`. Each file exists as `.png` (what it should look like) and `.html` (exact markup, inline styles and pt-BR copy).

How to use them: same rules as `docs/mockups/README.md` and `docs/mockups/seo/README.md`.
- Rebuild with `packages/ui` components and tokens; never paste inline styles or hex values.
- Numbers, names, banks ("Banco A"…"Banco F"), schools, parks and listings are examples. The yellow "Demonstrativo" badge appears in the app only when `SourceInfo.is_demo` is true.
- The public header and footer are the site's existing ones (`MarketplaceNav`), as in the mockups.
- The Selic value in the rate mockups (10,75% a.a.) is a sample from the brief, not the real rate.
- If a mockup conflicts with CLAUDE.md, DESIGN_SYSTEM.md or a data/privacy rule, the docs win; flag it.

| Folder | What | URL / where | Files |
|---|---|---|---|
| `00-overview` | Sources → pages → leads, shared rules | — | overview |
| `01-iptu-register` | "Sobre o prédio" on the building page; unit-area picker in the valuation tool; buildings on the street | `/condominio/…`, `/quanto-vale-meu-imovel/…`, `/rua/…` | building-desktop, building-mobile, valuation-desktop, valuation-mobile, states-components |
| `02-building-permits` | Obras e prédios novos; block on neighborhood/street pages; broker home card; backoffice Incorporadoras | `/obras/sao-paulo/[bairro]`, app Início, `/bo/incorporadoras` | desktop, mobile, states-components, backoffice-developers |
| `03-central-bank-rates` | Taxa de juros hoje; RateSourceLine on simulators; broker card | `/juros-financiamento-imobiliario` | desktop, mobile, states-components |
| `04-neighborhood-guide` | Morar no bairro (GeoSampa, IBGE, editorial slot = SEO #8); "O que tem perto"; near-metro filter and badge | `/bairros/sao-paulo/[bairro]`, `/imovel/[slug]` | desktop, mobile, states-components |
| `05-market-report` | Broker "Relatório de mercado" builder; owner's public page; plan lock and states | app `/app/imoveis/[id]/relatorio`, public `/relatorio/[token]` | builder-desktop, builder-mobile, public-mobile, public-desktop, states-components |
| `06-backoffice-data-sources` | Source status, run history, refresh | `/bo/dados-publicos` | desktop, read-only-running, states-components |

Build instructions: `docs/prompts/PROMPT_PUBLIC_DATA_BUILD.md`.
