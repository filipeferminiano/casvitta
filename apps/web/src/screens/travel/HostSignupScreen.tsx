'use client';

import { Button, Input, Panel } from '@casvitta/ui';
import { useTranslations } from 'next-intl';
import { useEffect, useState, type FormEvent } from 'react';

import { track } from '@/lib/analytics';
import { requestEmailLink } from '@/lib/data/signup';
import { rememberHostIntent } from '@/lib/travel-host-intent';

const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

/**
 * /viajar/anunciar/cadastro: the account step of the host onboarding (VG10). The e-mailed link
 * opens the rest (quem é você, verificação, hospedagem, calendário, preços, recebimento) on the
 * app host, signed in.
 */
export function HostSignupScreen() {
  const t = useTranslations('travel.hostSignup');
  const [mode, setMode] = useState<'sign_up' | 'sign_in'>('sign_up');
  const [errors, setErrors] = useState<{ name?: string; email?: string; form?: string }>({});
  const [sending, setSending] = useState(false);
  const [sentTo, setSentTo] = useState<string | null>(null);

  useEffect(() => {
    track({ name: 'host_onboarding_step', step: 'account', host_kind: '' });
  }, []);

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const name = String(form.get('name') ?? '').trim();
    const email = String(form.get('email') ?? '').trim();
    const found: typeof errors = {};
    if (mode === 'sign_up' && name.length < 2) found.name = t('errors.name');
    if (!EMAIL.test(email)) found.email = t('errors.email');
    setErrors(found);
    if (Object.keys(found).length) return;
    setSending(true);
    rememberHostIntent();
    const result = await requestEmailLink({
      intent: mode,
      email,
      name: mode === 'sign_up' ? name : undefined,
    });
    setSending(false);
    if (!result.ok) {
      setErrors({ form: t('errors.generic') });
      return;
    }
    setSentTo(email);
  };

  if (sentTo) {
    return (
      <Panel>
        <div role="status" className="flex flex-col gap-2">
          <h2 className="type-title">{t('sentTitle')}</h2>
          <p className="type-body text-fg-strong">{t('sent', { email: sentTo })}</p>
        </div>
      </Panel>
    );
  }
  return (
    <form noValidate onSubmit={submit} className="flex flex-col gap-4">
      {mode === 'sign_up' ? (
        <Input name="name" label={t('name')} autoComplete="name" error={errors.name} />
      ) : null}
      <Input
        name="email"
        type="email"
        label={t('email')}
        autoComplete="email"
        error={errors.email}
      />
      {errors.form ? (
        <p role="alert" className="rounded-control bg-danger-subtle px-3 py-2 type-body-s">
          {errors.form}
        </p>
      ) : null}
      <Button type="submit" loading={sending} loadingLabel={t('sending')}>
        {t('submit')}
      </Button>
      <Button variant="ghost" onClick={() => setMode(mode === 'sign_up' ? 'sign_in' : 'sign_up')}>
        {mode === 'sign_up' ? t('haveAccount') : t('title')}
      </Button>
    </form>
  );
}
