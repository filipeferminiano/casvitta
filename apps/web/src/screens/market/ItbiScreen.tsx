import { Callout, DataTable } from '@casvitta/ui';
import Link from 'next/link';
import { getTranslations } from 'next-intl/server';

import type { ItbiNeighborhoodRow, ItbiPage } from '@/lib/data/market';
import { formatBRL } from '@/lib/format';
import { computeItbi } from '@/lib/itbi';

import { AlertForm } from './AlertForm';
import { ItbiCalculator } from './ItbiCalculator';
import { JsonLd, breadcrumbList, webApplication } from './MarketJsonLd';
import { MarketSimulator } from './MarketSimulator';
import { ContinueLinks, MarketBreadcrumbs, SourceLine, linkClass, pageClass } from './MarketParts';

export const PREFEITURA_ITBI_URL = 'https://prefeitura.sp.gov.br/web/fazenda/servicos/itbi/';
/** Official sources of the rules on this page (checked 27/11/2026; see SEO_CHANGES.md). */
const SOURCES = [
  ['law', 'https://legislacao.prefeitura.sp.gov.br/leis/lei-11154-de-30-de-dezembro-de-1991'],
  ['calculation', 'https://prefeitura.sp.gov.br/web/fazenda/w/servicos/itbi/2513'],
  ['exemptions', 'https://prefeitura.sp.gov.br/web/fazenda/w/servicos/itbi/2517'],
  ['deadlines', 'https://prefeitura.sp.gov.br/web/fazenda/w/servicos/itbi/2519'],
  ['faq', 'https://prefeitura.sp.gov.br/web/fazenda/w/servicos/itbi/6278'],
  ['vvr', 'https://itbi.prefeitura.sp.gov.br/valorreferencia/tvm/frm_tvm_consulta_valor.aspx'],
  ['guide', 'https://itbi.prefeitura.sp.gov.br/emissaodamsp/#/?tipo=SQL'],
  [
    'stj',
    'https://processo.stj.jus.br/repetitivos/temas_repetitivos/pesquisa.jsp?novaConsulta=true&tipo_pesquisa=T&cod_tema_inicial=1113&cod_tema_final=1113',
  ],
] as const;
const RULES_CHECKED = '27/11/2026';
/** Ordered by the searches they answer: aliquota, como calcular, base, financiamento… */
const QUESTIONS = [
  'rate',
  'howTo',
  'base',
  'financing',
  'exemption',
  'who',
  'when',
  'late',
  'guide',
] as const;
const EXAMPLE_PRICE = 50_000_000;
const pct = (bps: number) =>
  (bps / 100).toLocaleString('pt-BR', { minimumFractionDigits: 0, maximumFractionDigits: 2 });

/**
 * 02 · /itbi/{cidade}. Legal copy is configuration that a person reviews against current law:
 * until rules.reviewed is true the page is noindex, shows "texto a revisar" and has no FAQPage.
 */
export async function ItbiScreen({ page }: { page: ItbiPage }) {
  const t = await getTranslations('market.itbi');
  const tMarket = await getTranslations('market');
  const rules = page.rules;
  const review = rules.reviewed ? undefined : t('review');
  const self = { slug: 'itbi', name: t('crumb'), path: page.city.path };
  const city = { slug: page.city.slug, name: page.city.name, path: `/preco-m2/${page.city.slug}` };
  const crumbs = [city, self];
  const rows = [...(page.city_row ? [page.city_row] : []), ...page.neighborhoods];
  const year = rules.effective_from.slice(0, 4);
  const cash = computeItbi(rules, { priceCents: EXAMPLE_PRICE });
  const limits = rules.sfh_limit_cents != null && rules.sfh_property_limit_cents != null;
  const values = {
    rate: pct(rules.rate_bps),
    sfhRate: pct(rules.sfh_rate_bps),
    year,
    limits: limits ? 'set' : 'unset',
    sfhCap: rules.sfh_limit_cents != null ? formatBRL(rules.sfh_limit_cents) : '',
    propertyLimit:
      rules.sfh_property_limit_cents != null ? formatBRL(rules.sfh_property_limit_cents) : '',
    exemption: rules.exemption_limit_cents != null ? 'set' : 'unset',
    exemptionLimit:
      rules.exemption_limit_cents != null ? formatBRL(rules.exemption_limit_cents) : '',
    examplePrice: formatBRL(EXAMPLE_PRICE),
    exampleTax: formatBRL(cash?.totalCents ?? 0),
  };
  const examples = itbiExamples(rules);

  return (
    <div className={pageClass}>
      <JsonLd
        data={[
          breadcrumbList(crumbs),
          webApplication({
            name: t('appName'),
            path: page.city.path,
            description: t('lead', values),
          }),
          ...(rules.reviewed
            ? [
                {
                  '@context': 'https://schema.org',
                  '@type': 'FAQPage',
                  mainEntity: QUESTIONS.map((q) => ({
                    '@type': 'Question',
                    name: t(`faq.${q}.question`),
                    acceptedAnswer: { '@type': 'Answer', text: t(`faq.${q}.answer`, values) },
                  })),
                },
              ]
            : []),
        ]}
      />
      <MarketBreadcrumbs
        items={crumbs}
        label={tMarket('breadcrumbLabel')}
        demo={page.source.is_demo}
      />
      <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:items-start">
        <header className="flex flex-col gap-3">
          <p className="type-eyebrow">{t('eyebrow')}</p>
          <h1 className="type-display-l">{t('title', { city: page.city.name })}</h1>
          <p className="max-w-[60ch] type-body text-fg-strong" data-testid="lead">
            {t('lead', values)}
          </p>
          {review ? <Callout tone="attention">{review}</Callout> : null}
          <ul className="hidden list-disc pl-5 type-body-s text-fg-strong lg:block">
            {(['rate', 'sfh', 'base', 'payer'] as const).map((k) => (
              <li key={k}>{t(`summary.${k}`, values)}</li>
            ))}
          </ul>
          <p className="type-caption">{t('effective', { date: rules.effective_from })}</p>
        </header>
        <ItbiCalculator
          rules={rules}
          reviewMarker={review}
          registry={
            rules.registry_low_cents != null && rules.registry_high_cents != null
              ? { low: rules.registry_low_cents, high: rules.registry_high_cents }
              : null
          }
        />
      </div>

      {rows.length ? (
        <section aria-labelledby="bairros" className="flex flex-col gap-3">
          <h2 id="bairros" className="type-title">
            {t('table.title')}
          </h2>
          <DataTable<ItbiNeighborhoodRow>
            caption={t('table.caption', { city: page.city.name })}
            rows={rows}
            rowKey={(row) => row.place.slug}
            columns={[
              {
                key: 'name',
                header: t('table.neighborhood'),
                cell: (row) =>
                  row === page.city_row ? (
                    <strong>{row.place.name}</strong>
                  ) : (
                    <Link href={row.place.path} className={linkClass}>
                      {row.place.name}
                    </Link>
                  ),
              },
              {
                key: 'value',
                header: t('table.medianValue'),
                numeric: true,
                cell: (row) =>
                  row.median_value_cents != null
                    ? formatBRL(row.median_value_cents)
                    : tMarket('fewSales'),
              },
              {
                key: 'itbi',
                header: t('table.medianItbi'),
                numeric: true,
                cell: (row) =>
                  row.median_itbi_cents != null ? formatBRL(row.median_itbi_cents) : '—',
              },
            ]}
          />
          <p className="type-caption">{t('table.note')}</p>
          <SourceLine source={page.source} />
        </section>
      ) : null}

      <section aria-labelledby="exemplos" className="flex flex-col gap-3">
        <h2 id="exemplos" className="type-title">
          {t('examples.title')}
        </h2>
        <DataTable<ItbiExample>
          caption={t('examples.caption')}
          rows={examples}
          rowKey={(row) => row.key}
          columns={[
            {
              key: 'case',
              header: t('examples.case'),
              cell: (row) =>
                t(`examples.${row.key}`, {
                  price: formatBRL(row.priceCents),
                  financed: formatBRL(row.financedCents ?? 0),
                }),
            },
            {
              key: 'base',
              header: t('examples.base'),
              numeric: true,
              cell: (row) => formatBRL(row.baseCents),
            },
            {
              key: 'itbi',
              header: t('examples.itbi'),
              numeric: true,
              cell: (row) => <strong>{formatBRL(row.totalCents)}</strong>,
            },
          ]}
        />
        {review ? <span className="type-caption">{review}</span> : null}
      </section>

      <MarketSimulator
        medianValueCents={page.city_row?.median_value_cents}
        where={tMarket('simulator.inCity', { city: page.city.name })}
        itemId={`itbi-${page.city.slug}`}
      />
      <section aria-labelledby="perguntas" className="flex max-w-[65ch] flex-col gap-5">
        <h2 id="perguntas" className="sr-only">
          {t('faq.title')}
        </h2>
        {QUESTIONS.map((q) => (
          <div key={q} className="flex flex-col gap-1">
            <h2 className="type-title">{t(`faq.${q}.question`)}</h2>
            <p className="type-body">{t(`faq.${q}.answer`, values)}</p>
            {review ? <span className="type-caption">{review}</span> : null}
          </div>
        ))}
        <a href={PREFEITURA_ITBI_URL} className={linkClass} rel="noopener">
          {t('official')}
        </a>
      </section>

      <section aria-labelledby="fontes" className="flex max-w-[65ch] flex-col gap-2">
        <h2 id="fontes" className="type-title">
          {t('sources.title')}
        </h2>
        <ul className="flex flex-col gap-1">
          {SOURCES.map(([key, href]) => (
            <li key={key}>
              <a
                href={href}
                className={`${linkClass} inline-flex min-h-11 items-center`}
                rel="noopener"
              >
                {t(`sources.${key}`)}
              </a>
            </li>
          ))}
        </ul>
        <p className="type-caption">{t('sources.checked', { date: RULES_CHECKED })}</p>
      </section>

      <section aria-label={tMarket('alert.itbi.title')} className="max-w-xl">
        <AlertForm
          variant="itbi"
          intents={['buy', 'researching']}
          target={{ scope: 'city', city: page.city.slug }}
        />
      </section>

      <ContinueLinks
        groups={[
          {
            title: t('continue.tools'),
            links: [
              { href: '/quanto-vale-meu-imovel', label: t('continue.valuation') },
              { href: city.path, label: t('continue.cityIndex') },
            ],
          },
        ]}
      />
    </div>
  );
}

type ItbiExample = {
  key: 'cash' | 'sfh' | 'above';
  priceCents: number;
  financedCents: number | null;
  baseCents: number;
  totalCents: number;
};

/**
 * Worked examples computed with the same function as the calculator, so they follow the
 * configured rules. "Above the SFH limit" only when that limit is configured.
 */
export function itbiExamples(rules: ItbiPage['rules']): ItbiExample[] {
  const cases: { key: ItbiExample['key']; price: number; financed: number | null }[] = [
    { key: 'cash', price: EXAMPLE_PRICE, financed: null },
    { key: 'sfh', price: 70_000_000, financed: 40_000_000 },
  ];
  if (rules.sfh_property_limit_cents != null) {
    cases.push({ key: 'above', price: 90_000_000, financed: 50_000_000 });
  }
  return cases.flatMap(({ key, price, financed }) => {
    const result = computeItbi(rules, { priceCents: price, financedCents: financed, sfh: true });
    return result
      ? [
          {
            key,
            priceCents: price,
            financedCents: financed,
            baseCents: result.baseCents,
            totalCents: result.totalCents,
          },
        ]
      : [];
  });
}
