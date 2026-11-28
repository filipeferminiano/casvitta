'use client';

import { useId, useState, type FormEvent, type ReactNode } from 'react';

import { cn } from '../lib/cn.ts';
import { Button } from './Button.tsx';
import { controlClasses, Field } from './Field.tsx';

export type TripSearchOption = {
  /** Opaque value returned on submit (e.g. "rs/gramado"). */
  value: string;
  /** What people type and see ("Gramado, RS"). */
  label: string;
};

export type TripSearchShortcut = {
  id: string;
  label: string;
  /** Peak-date shortcuts fill the dates (ISO yyyy-mm-dd). */
  checkin?: string;
  checkout?: string;
  /** Filter shortcuts (pet, pé na areia) pass a key the page turns into a filter. */
  filter?: string;
};

export type TripSearchValue = {
  /** The text in the destination box. */
  query: string;
  /** The option whose label (or value) matches the text, accents and case ignored. */
  match: TripSearchOption | null;
  checkin: string;
  checkout: string;
  guests: number;
  filters: string[];
};

export type TripSearchLabels = {
  destination: string;
  destinationPlaceholder: string;
  checkin: string;
  checkout: string;
  guests: string;
  guestsOption: (count: number) => string;
  submit: string;
  shortcuts: string;
  /** "Escolha a data de saída" when only one date is set. */
  dateMissing: string;
  dateOrder: string;
  datePast: string;
};

export type TripSearchProps = {
  labels: TripSearchLabels;
  options: TripSearchOption[];
  /** Today in São Paulo (yyyy-mm-dd): the earliest check-in. */
  today: string;
  defaultValue?: Partial<Pick<TripSearchValue, 'query' | 'checkin' | 'checkout' | 'guests'>>;
  shortcuts?: TripSearchShortcut[];
  maxGuests?: number;
  /**
   * Called with valid dates. Return an error message to show under the destination (no match),
   * or nothing when the search goes ahead.
   */
  onSubmit: (value: TripSearchValue) => string | undefined | void;
  /** Extra content under the shortcuts (e.g. the partner disclosure). */
  footer?: ReactNode;
  className?: string;
};

const normalize = (text: string) =>
  text
    .normalize('NFD')
    .replace(/\p{Diacritic}/gu, '')
    .toLowerCase()
    .trim();

export function matchOption(query: string, options: TripSearchOption[]): TripSearchOption | null {
  const wanted = normalize(query);
  if (!wanted) return null;
  return (
    options.find((o) => normalize(o.label) === wanted || o.value === wanted) ??
    // "Gramado" alone matches "Gramado, RS" when it is the only one.
    (() => {
      const byName = options.filter((o) => normalize(o.label.split(',')[0] ?? '') === wanted);
      return byName.length === 1 ? byName[0]! : null;
    })()
  );
}

type DateErrors = { checkin?: string; checkout?: string };

export function validateDates(
  checkin: string,
  checkout: string,
  today: string,
  labels: Pick<TripSearchLabels, 'dateMissing' | 'dateOrder' | 'datePast'>,
): DateErrors {
  if (!checkin && !checkout) return {};
  if (checkin && checkin < today) return { checkin: labels.datePast };
  if (!checkin) return { checkin: labels.dateMissing };
  if (!checkout) return { checkout: labels.dateMissing };
  if (checkout <= checkin) return { checkout: labels.dateOrder };
  return {};
}

/**
 * Destination, dates and guests for Casvitta Viagens (VG2 and the travel pages). States: empty,
 * filled, date error. Dates are optional; when given, the stay must have at least one night.
 */
export function TripSearch({
  labels,
  options,
  today,
  defaultValue,
  shortcuts,
  maxGuests = 16,
  onSubmit,
  footer,
  className,
}: TripSearchProps) {
  const listId = useId();
  const [query, setQuery] = useState(defaultValue?.query ?? '');
  const [checkin, setCheckin] = useState(defaultValue?.checkin ?? '');
  const [checkout, setCheckout] = useState(defaultValue?.checkout ?? '');
  const [guests, setGuests] = useState(defaultValue?.guests ?? 2);
  const [filters, setFilters] = useState<string[]>([]);
  const [dateErrors, setDateErrors] = useState<DateErrors>({});
  const [destinationError, setDestinationError] = useState<string | null>(null);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const errors = validateDates(checkin, checkout, today, labels);
    setDateErrors(errors);
    if (errors.checkin || errors.checkout) return;
    const error = onSubmit({
      query,
      match: matchOption(query, options),
      checkin,
      checkout,
      guests,
      filters,
    });
    setDestinationError(error || null);
  };

  const applyShortcut = (shortcut: TripSearchShortcut) => {
    if (shortcut.checkin && shortcut.checkout) {
      setCheckin(shortcut.checkin);
      setCheckout(shortcut.checkout);
      setDateErrors({});
    }
    const { filter } = shortcut;
    if (filter) {
      setFilters((current) =>
        current.includes(filter) ? current.filter((f) => f !== filter) : [...current, filter],
      );
    }
  };

  const shortcutPressed = (shortcut: TripSearchShortcut) =>
    shortcut.filter
      ? filters.includes(shortcut.filter)
      : checkin === shortcut.checkin && checkout === shortcut.checkout;

  return (
    <form
      role="search"
      noValidate
      onSubmit={submit}
      className={cn('flex flex-col gap-3 rounded-card bg-panel p-4 text-fg', className)}
    >
      <div className="grid grid-cols-2 gap-3 md:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1fr)_minmax(0,1fr)_auto] md:items-start">
        <Field
          label={labels.destination}
          error={destinationError}
          className="col-span-2 md:col-span-1"
        >
          {(field) => (
            <>
              <input
                {...field}
                type="text"
                name="destino"
                list={listId}
                autoComplete="off"
                placeholder={labels.destinationPlaceholder}
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setDestinationError(null);
                }}
                className={controlClasses}
              />
              <datalist id={listId}>
                {options.map((o) => (
                  <option key={o.value} value={o.label} />
                ))}
              </datalist>
            </>
          )}
        </Field>
        <Field label={labels.checkin} error={dateErrors.checkin}>
          {(field) => (
            <input
              {...field}
              type="date"
              name="entrada"
              min={today}
              value={checkin}
              onChange={(e) => {
                setCheckin(e.target.value);
                setDateErrors({});
              }}
              className={controlClasses}
            />
          )}
        </Field>
        <Field label={labels.checkout} error={dateErrors.checkout}>
          {(field) => (
            <input
              {...field}
              type="date"
              name="saida"
              min={checkin || today}
              value={checkout}
              onChange={(e) => {
                setCheckout(e.target.value);
                setDateErrors({});
              }}
              className={controlClasses}
            />
          )}
        </Field>
        <Field label={labels.guests} className="col-span-2 md:col-span-1">
          {(field) => (
            <select
              {...field}
              name="hospedes"
              value={guests}
              onChange={(e) => setGuests(Number(e.target.value))}
              className={controlClasses}
            >
              {Array.from({ length: maxGuests }, (_, i) => i + 1).map((n) => (
                <option key={n} value={n}>
                  {labels.guestsOption(n)}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Button type="submit" className="col-span-2 md:col-span-1 md:mt-[26px]">
          {labels.submit}
        </Button>
      </div>
      {shortcuts?.length ? (
        <div className="flex flex-wrap items-center gap-2">
          <span className="type-caption">{labels.shortcuts}</span>
          {shortcuts.map((shortcut) => (
            <button
              key={shortcut.id}
              type="button"
              aria-pressed={shortcutPressed(shortcut)}
              onClick={() => applyShortcut(shortcut)}
              className="min-h-11 rounded-pill border border-line bg-subtle px-3 type-caption text-fg hover:border-fg-muted focus-visible:outline-2 focus-visible:outline-focus aria-pressed:border-action aria-pressed:bg-action-subtle aria-pressed:text-action-hover md:min-h-8"
            >
              {shortcut.label}
            </button>
          ))}
        </div>
      ) : null}
      {footer}
    </form>
  );
}
