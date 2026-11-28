import { Breadcrumbs, Button } from '@casvitta/ui';
import { MessageCircle } from 'lucide-react';
import Link from 'next/link';
import { getTranslations } from 'next-intl/server';

import { DemoBadge } from '@/components/badges';
import { stayPath, type RequestSummary } from '@/lib/data/travel';

import { fullDate, money } from './travel-format';

/**
 * /viajar/pedido/[codigo]: the request went to the host (AF4 without payment). The trip planner
 * with partner offers and the WhatsApp reminders opt-in arrive with TR-D1 and TR-D4. Shows no
 * guest data: anyone with the code sees the stay, the dates and the total only.
 */
export async function RequestSentScreen({ request }: { request: RequestSummary }) {
  const t = await getTranslations('travel');
  const stay = request.stay;
  const host = stay.host.display_name.split(' ')[0] ?? stay.host.display_name;
  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-6 px-4 py-8 md:px-8">
      <Breadcrumbs
        label={t('crumbs.label')}
        renderLink={(href, children) => <Link href={href}>{children}</Link>}
        items={[
          { label: t('crumbs.travel'), href: '/viajar' },
          { label: stay.code, href: stayPath(stay.code) },
          { label: t('crumbs.request') },
        ]}
      />
      <header className="flex flex-col gap-2">
        <p className="flex items-center gap-2 font-mono type-eyebrow">
          {t('request.eyebrow', { code: request.code })}
          {stay.is_demo ? <DemoBadge /> : null}
        </p>
        <h1 className="type-display-l">{t('request.title')}</h1>
        <p className="type-body text-fg-strong">{t('request.lead', { host })}</p>
      </header>
      <Button asChild className="self-start bg-success hover:bg-success hover:brightness-95">
        <a
          href={request.whatsapp_url}
          data-whatsapp-location="stay_request"
          rel="noopener"
          target="_blank"
        >
          <MessageCircle aria-hidden="true" strokeWidth={1.6} className="size-5" />
          {t('request.cta')}
        </a>
      </Button>
      <section aria-labelledby="resumo" className="rounded-card border border-line bg-panel p-5">
        <h2 id="resumo" className="type-title">
          {t('request.summary')}
        </h2>
        <dl className="mt-3 divide-y divide-line">
          {[
            [t('request.stay'), `${stay.code} · ${stay.title}`],
            [t('request.dates'), `${fullDate(request.checkin)} a ${fullDate(request.checkout)}`],
            [t('request.guests'), t('common.guests', { count: request.guests })],
            [t('request.total'), money(request.total_cents)],
          ].map(([label, value]) => (
            <div key={label} className="flex justify-between gap-4 py-2.5">
              <dt className="type-body-s text-fg-strong">{label}</dt>
              <dd className="text-right type-body-s font-semibold">{value}</dd>
            </div>
          ))}
        </dl>
      </section>
      <section aria-labelledby="proximos" className="flex flex-col gap-2">
        <h2 id="proximos" className="type-title">
          {t('request.next')}
        </h2>
        <ol className="flex list-decimal flex-col gap-1 pl-5 type-body-s">
          {Object.values(t.raw('request.steps') as Record<string, string>).map((step) => (
            <li key={step}>{step}</li>
          ))}
        </ol>
      </section>
      <Link href={stayPath(stay.code)} className="type-body-s text-action underline">
        {t('request.back')}
      </Link>
    </div>
  );
}
