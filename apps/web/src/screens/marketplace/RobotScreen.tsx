import { useTranslations } from 'next-intl';

const ITEMS = {
  what: ['listings', 'businesses'],
  not: ['login', 'people'],
  how: ['pace', 'robots', 'backoff'],
} as const;

/** /robo: what CasvittaBot collects and how to block it or ask for removal (CLAUDE.md §8.3). */
export function RobotScreen({ contactEmail }: { contactEmail: string }) {
  const t = useTranslations('marketplace.robot');
  const list = (key: keyof typeof ITEMS) => (
    <ul className="type-body flex list-disc flex-col gap-2 pl-5">
      {ITEMS[key].map((item) => (
        <li key={item}>{t(`${key}.${item}`)}</li>
      ))}
    </ul>
  );
  return (
    <article className="mx-auto flex max-w-3xl flex-col gap-8 px-4 py-10">
      <header className="flex flex-col gap-3">
        <h1 className="type-display-l">{t('title')}</h1>
        <p className="type-body text-fg-muted">{t('lead')}</p>
        <code className="type-code bg-subtle w-fit rounded-md px-2 py-1">
          CasvittaBot/1.0 (+https://casvitta.com.br/robo)
        </code>
      </header>
      <section className="flex flex-col gap-3">
        <h2 className="type-title">{t('whatTitle')}</h2>
        {list('what')}
      </section>
      <section className="flex flex-col gap-3">
        <h2 className="type-title">{t('notTitle')}</h2>
        {list('not')}
      </section>
      <section className="flex flex-col gap-3">
        <h2 className="type-title">{t('showTitle')}</h2>
        <p className="type-body">{t('show')}</p>
      </section>
      <section className="flex flex-col gap-3">
        <h2 className="type-title">{t('howTitle')}</h2>
        {list('how')}
      </section>
      <section className="flex flex-col gap-3">
        <h2 className="type-title">{t('blockTitle')}</h2>
        <p className="type-body">{t('block')}</p>
        <pre className="type-code bg-subtle rounded-md p-3">
          {'User-agent: CasvittaBot\nDisallow: /'}
        </pre>
      </section>
      <section className="flex flex-col gap-3">
        <h2 className="type-title">{t('removeTitle')}</h2>
        {contactEmail ? (
          <p className="type-body">
            {t.rich('removeEmail', {
              address: contactEmail,
              email: (chunks) => (
                <a className="text-action underline" href={`mailto:${contactEmail}`}>
                  {chunks}
                </a>
              ),
            })}
          </p>
        ) : null}
        <p className="type-body">{t('removeSoon')}</p>
      </section>
    </article>
  );
}
