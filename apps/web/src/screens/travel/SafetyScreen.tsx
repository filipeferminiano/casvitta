import { Breadcrumbs, Callout, FaqList } from '@casvitta/ui';
import Link from 'next/link';
import { getTranslations } from 'next-intl/server';

import { LEGAL_STATEMENTS, unconfirmedStatements } from '@/config/travel-legal';

type Step = { title: string; text: string };

/** /viajar/seguranca (TP5): how to rent for the season without falling for a scam. */
export async function SafetyScreen() {
  const t = await getTranslations('travel');
  const legal = (key: keyof typeof LEGAL_STATEMENTS) => t(`legal.${LEGAL_STATEMENTS[key].key}`);
  // Statements the owner hasn't confirmed yet (verified_at null) are left out of the page.
  const unconfirmed = new Set<string>(unconfirmedStatements());
  const steps = Object.values(t.raw('safety.steps.items') as Record<string, Step>);
  return (
    <div className="flex flex-col">
      <div className="bg-fg text-white">
        <div className="mx-auto flex max-w-5xl flex-col gap-4 px-4 py-10 md:px-8">
          <Breadcrumbs
            label={t('crumbs.label')}
            tone="inverse"
            renderLink={(href, children) => <Link href={href}>{children}</Link>}
            items={[
              { label: t('crumbs.home'), href: '/' },
              { label: t('crumbs.travel'), href: '/viajar' },
              { label: t('crumbs.safety') },
            ]}
          />
          <p className="type-eyebrow text-white/80">{t('safety.eyebrow')}</p>
          <h1 className="type-display-l text-balance md:type-display-xl">{t('safety.title')}</h1>
          <p className="max-w-2xl type-body text-white/85">{t('safety.lead')}</p>
        </div>
      </div>
      <div className="mx-auto flex w-full max-w-5xl flex-col gap-10 px-4 py-10 md:px-8">
        <div className="grid gap-6 md:grid-cols-2">
          <section
            aria-labelledby="sinais"
            className="flex flex-col gap-3 rounded-card border border-line bg-panel p-5"
          >
            <h2 id="sinais" className="type-title">
              {t('safety.signs.title')}
            </h2>
            <ul className="flex list-disc flex-col gap-1.5 pl-5 type-body-s">
              {Object.values(t.raw('safety.signs.items') as Record<string, string>).map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </section>
          <section
            aria-labelledby="confere"
            className="flex flex-col gap-3 rounded-card border border-line bg-panel p-5"
          >
            <h2 id="confere" className="type-title">
              {t('safety.checks.title')}
            </h2>
            <ul className="flex list-disc flex-col gap-1.5 pl-5 type-body-s">
              {Object.values(t.raw('safety.checks.items') as Record<string, string>).map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
            <Callout>{t('safety.checks.note')}</Callout>
          </section>
        </div>
        <section aria-labelledby="passos" className="flex flex-col gap-4">
          <h2 id="passos" className="type-title">
            {t('safety.steps.title')}
          </h2>
          <ol className="grid gap-4 md:grid-cols-4">
            {steps.map((step, i) => (
              <li
                key={step.title}
                className="flex flex-col gap-2 rounded-card border border-line bg-panel p-4"
              >
                <span className="font-mono type-caption">{String(i + 1).padStart(2, '0')}</span>
                <h3 className="type-body font-semibold">{step.title}</h3>
                <p className="type-body-s text-fg-muted">{step.text}</p>
              </li>
            ))}
          </ol>
        </section>
        <section id="condominio" aria-labelledby="faq" className="flex scroll-mt-20 flex-col gap-4">
          <h2 id="faq" className="type-title">
            {t('safety.faq.title')}
          </h2>
          <FaqList
            defaultOpen
            items={[
              {
                key: 'advance',
                statement: 'temporada_advance_rent' as const,
                question: t('safety.faq.advance.q'),
                answer: () =>
                  t('safety.faq.advance.a', { statement: legal('temporada_advance_rent') }),
              },
              {
                key: 'deposit',
                statement: null,
                question: t('safety.faq.deposit.q'),
                answer: () => t('safety.faq.deposit.a'),
              },
              {
                key: 'condo',
                statement: 'condo_short_term' as const,
                question: t('safety.faq.condo.q'),
                answer: () => t('safety.faq.condo.a', { statement: legal('condo_short_term') }),
              },
              {
                key: 'scam',
                statement: null,
                question: t('safety.faq.scam.q'),
                answer: () => t('safety.faq.scam.a'),
              },
            ]
              .filter((item) => !item.statement || !unconfirmed.has(item.statement))
              .map(({ key, question, answer }) => ({ key, question, answer: answer() }))}
          />
        </section>
      </div>
    </div>
  );
}
