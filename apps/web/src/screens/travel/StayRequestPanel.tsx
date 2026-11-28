'use client';

import { Button, Checkbox, Input, Select } from '@casvitta/ui';
import { MessageCircle } from 'lucide-react';
import { useRouter } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { useState, type FormEvent } from 'react';

import { track, toValue } from '@/lib/analytics';
import { api } from '@/lib/api';
import { requestPath } from '@/lib/data/travel';

type Errors = Partial<Record<'name' | 'phone' | 'consent' | 'form', string>>;

const PHONE = /^\(?\d{2}\)?\s?9?\d{4}-?\d{4}$/;

/**
 * "Pedir reserva no WhatsApp" (TP3): a short form (name, WhatsApp, consent never pre-checked),
 * the request goes to the host's Conversas and WhatsApp, then the guest lands on the "pedido
 * enviado" page with the wa.me link. Only shown with valid dates and a verified host.
 */
export function StayRequestPanel({
  code,
  hostName,
  checkin,
  checkout,
  guests,
  nights,
  totalCents,
  bookingMode,
  capacity,
}: {
  code: string;
  hostName: string;
  checkin: string;
  checkout: string;
  guests: number;
  nights: number;
  totalCents: number;
  bookingMode: string;
  capacity: number;
}) {
  const t = useTranslations('travel.stay.request');
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [sending, setSending] = useState(false);
  const [errors, setErrors] = useState<Errors>({});
  const [adults, setAdults] = useState(Math.max(1, guests));
  const [children, setChildren] = useState(0);

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const name = String(form.get('name') ?? '').trim();
    const phone = String(form.get('phone') ?? '').trim();
    const consent = form.get('consent') === 'on';
    const found: Errors = {};
    if (name.length < 2) found.name = t('errors.name');
    if (!PHONE.test(phone.replace(/^\+?55\s?/, ''))) found.phone = t('errors.phone');
    if (!consent) found.consent = t('errors.consent');
    setErrors(found);
    if (Object.keys(found).length) return;
    setSending(true);
    const { data, response } = await api.POST('/v1/public/travel/stays/{code}/requests', {
      params: { path: { code } },
      body: {
        name,
        phone,
        checkin,
        checkout,
        adults,
        children,
        consent_whatsapp: true,
        consent_text: t('consent'),
        page_url: window.location.pathname,
      },
    });
    if (!data) {
      setSending(false);
      setErrors({
        form:
          response.status === 409
            ? t('errors.dates_taken')
            : response.status === 403
              ? t('errors.unverified')
              : response.status === 422
                ? t('errors.phone')
                : t('errors.generic'),
      });
      return;
    }
    track({
      name: 'generate_lead',
      lead_type: 'stay_request',
      page_path: window.location.pathname,
      marketing_consent: false,
      booking_mode: bookingMode,
      nights,
      guests: adults + children,
      value: toValue(totalCents),
      currency: 'BRL',
    });
    router.push(requestPath(data.code));
  };

  if (!open) {
    return (
      <div className="flex flex-col gap-2">
        <Button
          className="w-full bg-success hover:bg-success hover:brightness-95"
          onClick={() => setOpen(true)}
        >
          <MessageCircle aria-hidden="true" strokeWidth={1.6} className="size-5" />
          {t('cta')}
        </Button>
        <p className="type-caption">{t('note', { code, host: hostName })}</p>
      </div>
    );
  }

  const counts = Array.from({ length: capacity + 1 }, (_, i) => ({
    value: String(i),
    label: String(i),
  }));
  return (
    <form noValidate onSubmit={submit} className="flex flex-col gap-3" aria-label={t('title')}>
      <h3 className="type-body-s font-semibold">{t('title')}</h3>
      <Input name="name" label={t('name')} autoComplete="name" error={errors.name} />
      <Input
        name="phone"
        label={t('phone')}
        help={t('phoneHelp')}
        inputMode="tel"
        autoComplete="tel"
        error={errors.phone}
      />
      <div className="grid grid-cols-2 gap-3">
        <Select
          label={t('adults')}
          value={String(adults)}
          onValueChange={(v) => setAdults(Number(v))}
          options={counts.slice(1, capacity + 1 - children)}
        />
        <Select
          label={t('children')}
          value={String(children)}
          onValueChange={(v) => setChildren(Number(v))}
          options={counts.slice(0, capacity + 1 - adults)}
        />
      </div>
      <Checkbox name="consent" label={t('consent')} error={errors.consent} />
      {errors.form ? (
        <p
          role="alert"
          className="rounded-control bg-danger-subtle px-3 py-2 type-body-s text-fg-strong"
        >
          {errors.form}
        </p>
      ) : null}
      <Button type="submit" loading={sending} loadingLabel={t('sending')}>
        {t('submit')}
      </Button>
      <Button variant="ghost" onClick={() => setOpen(false)}>
        {t('cancel')}
      </Button>
    </form>
  );
}
