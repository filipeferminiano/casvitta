import { Button, DataTable } from '@casvitta/ui';
import Link from 'next/link';
import { getTranslations } from 'next-intl/server';

const KINDS = ['owner', 'inn_hotel', 'manager', 'broker'] as const;
const ROWS = ['price', 'pays', 'fee', 'calendar', 'reviews'] as const;
export const HOST_SIGNUP_PATH = '/viajar/anunciar/cadastro';

/** /viajar/anunciar (VG9). Reserva protegida shows as "em breve": payments are deferred. */
export async function HostsLandingScreen() {
  const t = await getTranslations('travel.hosts');
  return (
    <div className="flex flex-col">
      <div className="border-b border-line bg-paper">
        <div className="mx-auto flex max-w-7xl flex-col items-start gap-4 px-4 py-12 md:px-8 md:py-16 xl:px-20">
          <p className="type-eyebrow text-action">{t('eyebrow')}</p>
          <h1 className="max-w-2xl type-display-xl text-balance">{t('title')}</h1>
          <p className="max-w-2xl type-body text-fg-strong">{t('lead')}</p>
          <div className="flex flex-wrap gap-3">
            <Button asChild>
              <Link
                href={HOST_SIGNUP_PATH}
                data-track="begin_host_signup"
                data-track-location="hosts_landing"
              >
                {t('cta')}
              </Link>
            </Button>
            <Button asChild variant="secondary">
              <Link href="#como-funciona">{t('how')}</Link>
            </Button>
          </div>
        </div>
      </div>
      <div className="mx-auto flex w-full max-w-7xl flex-col gap-12 px-4 py-12 md:px-8 xl:px-20">
        <section aria-labelledby="quem" className="flex flex-col gap-4">
          <h2 id="quem" className="type-title">
            {t('who.title')}
          </h2>
          <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {KINDS.map((k) => (
              <li
                key={k}
                className="flex flex-col gap-2 rounded-card border border-line bg-panel p-5"
              >
                <h3 className="type-title text-[18px]">{t(`who.${k}.title`)}</h3>
                <p className="type-body-s text-fg-strong">{t(`who.${k}.text`)}</p>
                <p className="mt-auto type-caption">{t(`who.${k}.check`)}</p>
              </li>
            ))}
          </ul>
        </section>
        <section
          id="como-funciona"
          aria-labelledby="como"
          className="flex scroll-mt-20 flex-col gap-4"
        >
          <h2 id="como" className="type-title">
            {t('steps.title')}
          </h2>
          <ol className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {(['1', '2', '3', '4'] as const).map((n) => (
              <li
                key={n}
                className="flex flex-col gap-2 rounded-card border border-line bg-panel p-5"
              >
                <span className="font-mono type-caption text-action">{n.padStart(2, '0')}</span>
                <h3 className="type-title text-[18px]">{t(`steps.${n}.title`)}</h3>
                <p className="type-body-s text-fg-strong">{t(`steps.${n}.text`)}</p>
              </li>
            ))}
          </ol>
        </section>
        <section aria-labelledby="receber" className="flex flex-col gap-4">
          <h2 id="receber" className="type-title">
            {t('compare.title')}
          </h2>
          <DataTable
            caption={t('compare.caption')}
            rows={[...ROWS]}
            rowKey={(r) => r}
            columns={[
              { key: 'item', header: t('compare.item'), cell: (r) => t(`compare.rows.${r}`) },
              {
                key: 'whatsapp',
                header: t('compare.whatsapp'),
                cell: (r) => t(`compare.whatsappValues.${r}`),
              },
              {
                key: 'protected',
                header: t('compare.protected'),
                cell: () => <span className="text-fg-muted">{t('compare.soon')}</span>,
              },
            ]}
          />
        </section>
      </div>
    </div>
  );
}
