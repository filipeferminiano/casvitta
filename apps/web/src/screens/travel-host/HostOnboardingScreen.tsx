'use client';

import {
  Button,
  Checkbox,
  CurrencyInput,
  DataTable,
  Input,
  Panel,
  Select,
  SourceBadge,
  StatusPill,
  Stepper,
} from '@casvitta/ui';
import Link from 'next/link';
import { useTranslations } from 'next-intl';
import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from 'react';

import { track } from '@/lib/analytics';
import {
  TravelHostError,
  useAddFeed,
  useCreateStay,
  useHost,
  useHostDestinations,
  useHostStays,
  usePublishStay,
  useSaveHost,
  useSetRates,
  useSubmitVerification,
  useUpdateStay,
  useUploadDocument,
  type HostDocumentKind,
  type HostKindValue,
  type HostPrivate,
  type PublishBlocker,
} from '@/lib/data/travel-host';
import { formatDate } from '@/lib/format';

const STEPS = ['who', 'verification', 'stay', 'calendar', 'prices', 'payout'] as const;
type Step = (typeof STEPS)[number];
const KINDS: HostKindValue[] = ['owner', 'inn_hotel', 'manager', 'broker'];
const STAY_KINDS = ['house', 'chalet', 'apartment', 'studio', 'room'] as const;
const AMENITIES = ['fireplace', 'pool', 'breakfast', 'beachfront', 'sea_view', 'wifi', 'bbq', 'air_conditioning', 'kitchen', 'garden'] as const; // prettier-ignore
const STATUS_TONE = {
  valid: 'success',
  in_review: 'info',
  pending: 'attention',
  invalid: 'danger',
  not_informed: 'neutral',
} as const;
const UPLOAD_KINDS: Record<HostKindValue, HostDocumentKind[]> = {
  owner: ['identity', 'ownership'],
  inn_hotel: ['identity', 'cadastur', 'operating_license'],
  manager: ['identity', 'management_contract'],
  broker: [],
};

function useErrorText() {
  return (error: unknown) =>
    error instanceof TravelHostError && error.message ? error.message : null;
}

/** Step frame: title, lead, the form, and Voltar/Continuar. */
function StepCard({
  title,
  lead,
  children,
  onBack,
  error,
}: {
  title: string;
  lead: string;
  children: ReactNode;
  onBack?: () => void;
  error?: string | null;
}) {
  const t = useTranslations('travel.host.onboarding');
  return (
    <Panel className="flex flex-col gap-5">
      <header className="flex flex-col gap-1">
        <h2 className="type-title">{title}</h2>
        <p className="type-body-s text-fg-muted">{lead}</p>
      </header>
      {children}
      {error ? (
        <p role="alert" className="rounded-control bg-danger-subtle px-3 py-2 type-body-s">
          {error}
        </p>
      ) : null}
      {onBack ? (
        <div>
          <Button variant="secondary" size="sm" onClick={onBack}>
            {t('back')}
          </Button>
        </div>
      ) : null}
    </Panel>
  );
}

function GuestPreview({ host }: { host: HostPrivate | null | undefined }) {
  const t = useTranslations('travel');
  if (!host) return null;
  return (
    <Panel className="flex flex-col gap-2">
      <h3 className="type-body-s font-semibold">{t('host.onboarding.verification.preview')}</h3>
      <SourceBadge kind={host.source_kind}>{t(`common.source.${host.source_kind}`)}</SourceBadge>
      <p className="type-body-s">{t(`host.onboarding.verification.previewChecks.${host.kind}`)}</p>
      {host.kind === 'inn_hotel' ? (
        <p className="type-caption">{t('host.onboarding.verification.innRule')}</p>
      ) : null}
    </Panel>
  );
}

/** Host onboarding (VG10) on the app host: who you are, verification, stay, calendar, prices, payout. */
export function HostOnboardingScreen() {
  const t = useTranslations('travel.host');
  const host = useHost();
  const stays = useHostStays(Boolean(host.data));
  const [step, setStep] = useState<Step>('who');
  const [stayCode, setStayCode] = useState<string | null>(null);
  const code = stayCode ?? stays.data?.[0]?.code ?? null;

  useEffect(() => {
    track({ name: 'host_onboarding_step', step, host_kind: host.data?.kind ?? '' });
  }, [step, host.data?.kind]);

  const go = (next: Step) => {
    setStep(next);
    window.scrollTo({ top: 0 });
  };
  const index = STEPS.indexOf(step);
  const back = index > 0 ? () => go(STEPS[index - 1]!) : undefined;
  const forward = () => go(STEPS[Math.min(index + 1, STEPS.length - 1)]!);

  if (host.isLoading) return <p role="status">{t('loading')}</p>;

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-col gap-4">
        <h1 className="type-display-l">{t('title.onboarding')}</h1>
        <Stepper
          label={t('onboarding.stepsLabel')}
          steps={STEPS.map((s) => ({ key: s, label: t(`onboarding.steps.${s}`) }))}
          current={step}
          doneLabel="concluído"
        />
      </header>
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div>
          {step === 'who' ? <WhoStep host={host.data} onDone={forward} /> : null}
          {step === 'verification' && host.data ? (
            <VerificationStep host={host.data} onBack={back} onDone={forward} />
          ) : null}
          {step === 'stay' ? (
            <StayStep code={code} onBack={back} onDone={(c) => (setStayCode(c), forward())} />
          ) : null}
          {step === 'calendar' && code ? (
            <CalendarStep code={code} onBack={back} onDone={forward} />
          ) : null}
          {step === 'prices' && code ? (
            <PricesStep code={code} onBack={back} onDone={forward} />
          ) : null}
          {step === 'payout' && code ? <PayoutStep code={code} onBack={back} /> : null}
        </div>
        <aside>
          <GuestPreview host={host.data} />
        </aside>
      </div>
    </div>
  );
}

function WhoStep({ host, onDone }: { host: HostPrivate | null | undefined; onDone: () => void }) {
  const t = useTranslations('travel.host');
  const errorText = useErrorText();
  const save = useSaveHost();
  const [kind, setKind] = useState<HostKindValue>(host?.kind ?? 'owner');
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const value = (k: string) => String(form.get(k) ?? '').trim() || null;
    try {
      await save.mutateAsync({
        kind,
        display_name: value('display_name') ?? '',
        whatsapp: value('whatsapp') ?? '',
        cnpj: kind === 'inn_hotel' || kind === 'manager' ? value('cnpj') : null,
        cadastur_number: kind === 'inn_hotel' ? value('cadastur_number') : null,
        cadastur_expires_on: kind === 'inn_hotel' ? value('cadastur_expires_on') : null,
      });
      onDone();
    } catch {
      // shown below
    }
  };
  return (
    <StepCard
      title={t('onboarding.who.title')}
      lead={t('onboarding.who.lead')}
      error={save.error ? (errorText(save.error) ?? t('error.text')) : null}
    >
      <form noValidate onSubmit={submit} className="flex flex-col gap-4">
        <fieldset className="flex flex-col gap-2">
          <legend className="pb-2 type-body-s font-medium">{t('onboarding.who.kind')}</legend>
          <div className="grid gap-2 sm:grid-cols-2">
            {KINDS.map((k) => (
              <label
                key={k}
                className="flex min-h-11 cursor-pointer items-center gap-3 rounded-control border border-line bg-panel px-3 has-checked:border-action has-checked:bg-action-subtle"
              >
                <input
                  type="radio"
                  name="kind"
                  value={k}
                  checked={kind === k}
                  onChange={() => setKind(k)}
                  className="size-4 accent-[var(--color-action)]"
                />
                <span className="type-body-s font-medium">{t(`kinds.${k}`)}</span>
              </label>
            ))}
          </div>
        </fieldset>
        <Input
          name="display_name"
          label={t('onboarding.who.name')}
          help={t('onboarding.who.nameHelp')}
          defaultValue={host?.display_name ?? ''}
          required
        />
        <Input
          name="whatsapp"
          label={t('onboarding.who.whatsapp')}
          help={t('onboarding.who.whatsappHelp')}
          inputMode="tel"
          defaultValue={host?.whatsapp_e164 ?? ''}
          required
        />
        {kind === 'inn_hotel' || kind === 'manager' ? (
          <Input name="cnpj" label={t('onboarding.who.cnpj')} defaultValue={host?.cnpj ?? ''} />
        ) : null}
        {kind === 'inn_hotel' ? (
          <div className="grid gap-4 sm:grid-cols-2">
            <Input
              name="cadastur_number"
              label={t('onboarding.who.cadastur')}
              defaultValue={host?.cadastur_number ?? ''}
            />
            <Input
              name="cadastur_expires_on"
              type="date"
              label={t('onboarding.who.cadasturExpires')}
              defaultValue={host?.cadastur_expires_on ?? ''}
            />
          </div>
        ) : null}
        {kind === 'broker' ? (
          <p className="type-caption">{t('onboarding.who.brokerNote')}</p>
        ) : null}
        <div className="flex justify-end">
          <Button type="submit" loading={save.isPending} loadingLabel={t('onboarding.saving')}>
            {t('onboarding.next')}
          </Button>
        </div>
      </form>
    </StepCard>
  );
}

function VerificationStep({
  host,
  onBack,
  onDone,
}: {
  host: HostPrivate;
  onBack?: () => void;
  onDone: () => void;
}) {
  const t = useTranslations('travel.host.onboarding.verification');
  const tStep = useTranslations('travel.host.onboarding');
  const errorText = useErrorText();
  const upload = useUploadDocument();
  const submit = useSubmitVerification();
  const sent = new Map(host.documents.map((d) => [d.kind, d.filename]));
  const rows = [
    ...(host.kind === 'broker' ? (['creci'] as const) : host.required),
  ] as (keyof HostPrivate['checks'])[];
  const send = async () => {
    try {
      const out = await submit.mutateAsync();
      track({
        name: 'host_verification_submitted',
        host_kind: host.kind,
        docs_count: out.docs_count,
      });
      onDone();
    } catch {
      // shown below
    }
  };
  return (
    <StepCard
      title={t('title')}
      lead={t('lead')}
      onBack={onBack}
      error={
        (upload.error ?? submit.error) ? (errorText(upload.error ?? submit.error) ?? '') : null
      }
    >
      <DataTable
        caption={t('caption')}
        rows={rows}
        rowKey={(r) => r}
        columns={[
          { key: 'doc', header: t('document'), cell: (r) => t(`checks.${r}`) },
          {
            key: 'status',
            header: t('status'),
            cell: (r) => (
              <StatusPill tone={STATUS_TONE[host.checks[r]]}>
                {t(`statuses.${host.checks[r]}`)}
              </StatusPill>
            ),
          },
        ]}
      />
      {host.kind === 'broker' ? <p className="type-body-s">{t('brokerStatus')}</p> : null}
      <ul className="flex flex-col gap-3">
        {UPLOAD_KINDS[host.kind].map((kind) => (
          <li key={kind} className="flex flex-col gap-1">
            <label className="type-body-s font-medium" htmlFor={`doc-${kind}`}>
              {t(`documents.${kind}`)}
            </label>
            <input
              id={`doc-${kind}`}
              type="file"
              accept="application/pdf,image/jpeg,image/png"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) upload.mutate({ kind, file });
              }}
              className="type-body-s file:mr-3 file:min-h-11 file:rounded-control file:border file:border-fg file:bg-panel file:px-3 file:font-medium"
            />
            <span className="type-caption">
              {sent.has(kind) ? t('sent', { name: sent.get(kind) ?? '' }) : t('uploadHelp')}
            </span>
          </li>
        ))}
      </ul>
      {host.submitted_at ? (
        <p className="type-body-s">
          {t('submitted', { date: formatDate(new Date(host.submitted_at)) })}
        </p>
      ) : null}
      {host.review_reason ? (
        <p className="type-body-s">{t('reason', { reason: host.review_reason })}</p>
      ) : null}
      <div className="flex justify-end gap-3">
        {host.submitted_at && !host.missing_documents.length ? (
          <Button variant="secondary" onClick={onDone}>
            {tStep('next')}
          </Button>
        ) : null}
        <Button
          onClick={send}
          disabled={host.missing_documents.length > 0}
          loading={submit.isPending}
          loadingLabel={tStep('saving')}
        >
          {t('submit')}
        </Button>
      </div>
    </StepCard>
  );
}

function StayStep({
  code,
  onBack,
  onDone,
}: {
  code: string | null;
  onBack?: () => void;
  onDone: (code: string) => void;
}) {
  const t = useTranslations('travel.host.onboarding.stay');
  const tStep = useTranslations('travel.host.onboarding');
  const tCommon = useTranslations('travel.common');
  const errorText = useErrorText();
  const destinations = useHostDestinations();
  const create = useCreateStay();
  const update = useUpdateStay(code ?? '');
  const [destination, setDestination] = useState('');
  const [region, setRegion] = useState('');
  const [kind, setKind] = useState<(typeof STAY_KINDS)[number]>('house');
  const [condo, setCondo] = useState('not_applicable');
  const regions = useMemo(
    () => destinations.data?.find((d) => `${d.state}/${d.slug}` === destination)?.regions ?? [],
    [destinations.data, destination],
  );
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const [state, slug] = destination.split('/') as [string, string];
    const number = (k: string) => Number(form.get(k) ?? 0);
    const body = {
      destination_state: state,
      destination_slug: slug,
      region_slug: region || null,
      kind,
      title: String(form.get('title') ?? '').trim(),
      description: String(form.get('description') ?? '').trim(),
      capacity: number('capacity'),
      bedrooms: number('bedrooms'),
      bathrooms: number('bathrooms'),
      amenities: AMENITIES.filter((a) => form.get(`amenity-${a}`) === 'on'),
      parking: 0,
      checkin_time: '14:00',
      checkout_time: '11:00',
      max_pets: 0,
      parties_allowed: false,
      condo_statement: condo as 'not_applicable',
      condo_statement_on: form.get('condo_on') ? `${form.get('condo_on')}-01` : null,
    };
    try {
      const out = code ? await update.mutateAsync(body) : await create.mutateAsync(body);
      onDone(out.code);
    } catch {
      // shown below
    }
  };
  const failure = create.error ?? update.error;
  return (
    <StepCard
      title={t('title')}
      lead={t('lead')}
      onBack={onBack}
      error={failure ? (errorText(failure) ?? '') : null}
    >
      <form noValidate onSubmit={submit} className="flex flex-col gap-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <Select
            label={t('destination')}
            placeholder={t('destinationPlaceholder')}
            value={destination}
            onValueChange={(v) => (setDestination(v), setRegion(''))}
            options={(destinations.data ?? []).map((d) => ({
              value: `${d.state}/${d.slug}`,
              label: `${d.name}, ${d.state}`,
            }))}
          />
          <Select
            label={t('region')}
            placeholder={t('regionNone')}
            value={region}
            onValueChange={setRegion}
            disabled={!regions.length}
            options={regions.map((r) => ({ value: r.slug, label: r.name }))}
          />
        </div>
        <Select
          label={t('kind')}
          value={kind}
          onValueChange={(v) => setKind(v as typeof kind)}
          options={STAY_KINDS.map((k) => ({ value: k, label: t(`kinds.${k}`) }))}
        />
        <Input name="title" label={t('titleField')} help={t('titleHelp')} />
        <label className="flex flex-col gap-1.5">
          <span className="type-body-s font-medium">{t('description')}</span>
          <textarea
            name="description"
            rows={4}
            className="rounded-control border border-line bg-panel px-3 py-2 type-body-s"
          />
          <span className="type-caption">{t('descriptionHelp')}</span>
        </label>
        <div className="grid grid-cols-3 gap-4">
          <Input
            name="capacity"
            type="number"
            min={1}
            max={40}
            defaultValue={4}
            label={t('capacity')}
          />
          <Input
            name="bedrooms"
            type="number"
            min={0}
            max={40}
            defaultValue={2}
            label={t('bedrooms')}
          />
          <Input
            name="bathrooms"
            type="number"
            min={0}
            max={40}
            defaultValue={1}
            label={t('bathrooms')}
          />
        </div>
        <fieldset className="flex flex-col gap-2">
          <legend className="pb-2 type-body-s font-medium">{t('amenities')}</legend>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            {AMENITIES.map((a) => (
              <Checkbox key={a} name={`amenity-${a}`} label={tCommon(`amenities.${a}`)} />
            ))}
          </div>
        </fieldset>
        <div className="grid gap-4 sm:grid-cols-2">
          <Select
            label={t('condo')}
            value={condo}
            onValueChange={setCondo}
            options={(['not_applicable', 'allows', 'forbids', 'not_informed'] as const).map(
              (c) => ({
                value: c,
                label: t(`condoOptions.${c}`),
              }),
            )}
          />
          {condo === 'allows' ? <Input name="condo_on" type="month" label={t('condoOn')} /> : null}
        </div>
        <div className="flex justify-end">
          <Button
            type="submit"
            disabled={!destination}
            loading={create.isPending || update.isPending}
            loadingLabel={tStep('saving')}
          >
            {tStep('next')}
          </Button>
        </div>
      </form>
    </StepCard>
  );
}

function CalendarStep({
  code,
  onBack,
  onDone,
}: {
  code: string;
  onBack?: () => void;
  onDone: () => void;
}) {
  const t = useTranslations('travel.host.onboarding.calendar');
  const tSync = useTranslations('travel.host.sync');
  const errorText = useErrorText();
  const add = useAddFeed(code);
  const [platform, setPlatform] = useState<'airbnb' | 'booking' | 'other'>('airbnb');
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const url = String(new FormData(event.currentTarget).get('url') ?? '').trim();
    try {
      await add.mutateAsync({ platform, url });
      track({ name: 'connect_calendar', platform });
      onDone();
    } catch {
      // shown below
    }
  };
  return (
    <StepCard
      title={t('title')}
      lead={t('lead')}
      onBack={onBack}
      error={add.error ? (errorText(add.error) ?? '') : null}
    >
      <form noValidate onSubmit={submit} className="flex flex-col gap-4">
        <Select
          label={t('platform')}
          value={platform}
          onValueChange={(v) => setPlatform(v as typeof platform)}
          options={(['airbnb', 'booking', 'other'] as const).map((p) => ({
            value: p,
            label: tSync(`platforms.${p}`),
          }))}
        />
        <Input name="url" type="url" label={t('url')} placeholder="https://" />
        <div className="flex justify-end gap-3">
          <Button variant="secondary" onClick={onDone}>
            {t('skip')}
          </Button>
          <Button type="submit" loading={add.isPending}>
            {t('add')}
          </Button>
        </div>
      </form>
    </StepCard>
  );
}

function PricesStep({
  code,
  onBack,
  onDone,
}: {
  code: string;
  onBack?: () => void;
  onDone: () => void;
}) {
  const t = useTranslations('travel.host.onboarding.prices');
  const tStep = useTranslations('travel.host.onboarding');
  const errorText = useErrorText();
  const rates = useSetRates(code);
  const fees = useUpdateStay(code);
  const [base, setBase] = useState<number | null>(null);
  const [weekend, setWeekend] = useState<number | null>(null);
  const [cleaning, setCleaning] = useState<number | null>(null);
  const [deposit, setDeposit] = useState<number | null>(null);
  const [tax, setTax] = useState<number | null>(null);
  const [minNights, setMinNights] = useState(2);
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!base) return;
    try {
      await rates.mutateAsync([
        { name: 'Padrão', kind: 'base', nightly_cents: base, min_nights: minNights },
        ...(weekend
          ? [
              {
                name: 'Fins de semana',
                kind: 'weekdays' as const,
                nightly_cents: weekend,
                weekdays: [5, 6],
                min_nights: minNights,
              },
            ]
          : []),
      ]);
      await fees.mutateAsync({
        cleaning_fee_cents: cleaning,
        deposit_cents: deposit,
        tourism_tax_cents: tax,
      });
      onDone();
    } catch {
      // shown below
    }
  };
  const failure = rates.error ?? fees.error;
  return (
    <StepCard
      title={t('title')}
      lead={t('lead')}
      onBack={onBack}
      error={failure ? (errorText(failure) ?? '') : null}
    >
      <form noValidate onSubmit={submit} className="flex flex-col gap-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <CurrencyInput label={t('base')} value={base} onValueChange={setBase} />
          <Input
            type="number"
            min={1}
            max={30}
            label={t('minNights')}
            value={minNights}
            onChange={(e) => setMinNights(Number(e.target.value) || 1)}
          />
        </div>
        <CurrencyInput label={t('weekend')} value={weekend} onValueChange={setWeekend} />
        <div className="grid gap-4 sm:grid-cols-3">
          <CurrencyInput label={t('cleaning')} value={cleaning} onValueChange={setCleaning} />
          <CurrencyInput label={t('deposit')} value={deposit} onValueChange={setDeposit} />
          <CurrencyInput
            label={t('tourismTax')}
            help={t('tourismTaxHelp')}
            value={tax}
            onValueChange={setTax}
          />
        </div>
        <div className="flex justify-end">
          <Button
            type="submit"
            disabled={!base}
            loading={rates.isPending || fees.isPending}
            loadingLabel={tStep('saving')}
          >
            {tStep('next')}
          </Button>
        </div>
      </form>
    </StepCard>
  );
}

function PayoutStep({ code, onBack }: { code: string; onBack?: () => void }) {
  const t = useTranslations('travel.host.onboarding.payout');
  const host = useHost();
  const publish = usePublishStay(code);
  const [blockers, setBlockers] = useState<PublishBlocker[] | null>(null);
  const [published, setPublished] = useState(false);
  const go = async () => {
    try {
      const out = await publish.mutateAsync();
      setPublished(true);
      if (out.first_publication) {
        track({
          name: 'host_published',
          host_kind: host.data?.kind ?? '',
          booking_mode: 'whatsapp_request',
        });
      }
    } catch (error) {
      if (error instanceof TravelHostError && error.code === 'travel.publish_blocked') {
        // The API lists what is missing on the stay.
        const { api } = await import('@/lib/api');
        const { data } = await api.GET('/v1/travel/stays/{code}/blockers', {
          params: { path: { code } },
        });
        setBlockers(data ?? []);
      }
    }
  };
  return (
    <StepCard title={t('title')} lead={t('lead')} onBack={onBack}>
      <ul className="grid gap-3 sm:grid-cols-2">
        <li className="flex flex-col gap-1 rounded-card border-2 border-action bg-panel p-4">
          <span className="type-body-s font-semibold">{t('whatsapp')}</span>
          <span className="type-body-s text-fg-strong">{t('whatsappText')}</span>
        </li>
        <li className="flex flex-col gap-1 rounded-card border border-dashed border-line-dashed bg-panel p-4">
          <span className="flex items-center gap-2 type-body-s font-semibold">
            {t('protected')}
            <span className="rounded-pill bg-subtle px-2 type-caption">{t('soon')}</span>
          </span>
          <span className="type-body-s text-fg-muted">{t('protectedText')}</span>
        </li>
      </ul>
      {published ? (
        <div role="status" className="flex flex-col gap-2">
          <p className="type-body font-semibold text-success">{t('published')}</p>
          <div className="flex gap-3">
            <Button asChild variant="secondary">
              <a href={`/viajar/hospedagem/${code}`} target="_blank" rel="noopener">
                {t('openPublic')}
              </a>
            </Button>
            <Button asChild>
              <Link href="/viagens">{t('goDashboard')}</Link>
            </Button>
          </div>
        </div>
      ) : (
        <>
          {blockers?.length ? (
            <div
              role="alert"
              className="flex flex-col gap-1 rounded-control bg-attention-subtle px-3 py-2"
            >
              <p className="type-body-s font-semibold">{t('blockersTitle')}</p>
              <ul className="list-disc pl-5 type-body-s">
                {blockers.map((b) => (
                  <li key={b}>{t(`blockers.${b}`)}</li>
                ))}
              </ul>
            </div>
          ) : null}
          <div className="flex justify-end gap-3">
            <Button asChild variant="secondary">
              <Link href="/viagens">{t('goDashboard')}</Link>
            </Button>
            <Button onClick={go} loading={publish.isPending} loadingLabel={t('publishing')}>
              {t('publish')}
            </Button>
          </div>
        </>
      )}
    </StepCard>
  );
}
