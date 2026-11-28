import type { AnchorHTMLAttributes, ReactNode } from 'react';

import { cn } from '../lib/cn.ts';
import { PhotoPlaceholder } from './PhotoPlaceholder.tsx';

/**
 * Who lists the stay (board 11 · SourceBadge). Text comes from the caller (message catalog);
 * the partner kind is tinted so an external offer never passes for a verified host.
 */
export type SourceKind = 'verified_host' | 'inn_cadastur' | 'owner' | 'manager' | 'partner';

export function SourceBadge({
  kind,
  children,
  className,
}: {
  kind: SourceKind;
  children: ReactNode;
  className?: string;
}) {
  return (
    <span
      data-source-kind={kind}
      className={cn(
        'inline-flex items-center rounded-chip border px-2 py-0.5 text-[12px] leading-4 font-semibold whitespace-nowrap',
        kind === 'partner'
          ? 'border-attention-line bg-attention-subtle text-attention-fg'
          : 'border-line bg-panel text-fg',
        className,
      )}
    >
      {children}
    </span>
  );
}

export type StayCardProps = {
  href: string;
  title: string;
  /** "Planalto · Gramado". */
  place: ReactNode;
  /** "2 quartos · até 5 hóspedes". */
  specs: ReactNode;
  source: ReactNode;
  /** "Patrocinado" (always marked) and "Demonstrativo" badges. */
  badges?: ReactNode;
  /** Price in mono ("R$ 690") and its period ("/ noite", "/ pacote 6 noites", "total · 4 noites"). */
  price: ReactNode;
  priceUnit: ReactNode;
  /** Host name and, for brokers, the CRECI badge. */
  host: ReactNode;
  /** Availability or booking mode line ("Pedido pelo WhatsApp", "Últimas datas"). */
  footer?: ReactNode;
  photoLabel: string;
  /** Extra attributes for the link (analytics data-track-*). */
  linkProps?: AnchorHTMLAttributes<HTMLAnchorElement> & Record<`data-${string}`, string>;
  renderLink?: (
    href: string,
    props: AnchorHTMLAttributes<HTMLAnchorElement>,
    children: ReactNode,
  ) => ReactNode;
  className?: string;
};

/**
 * A stay in results, destination and peak-date lists. The whole card is clickable through the
 * title link (stretched), so screen readers hear one link with the title.
 */
export function StayCard({
  href,
  title,
  place,
  specs,
  source,
  badges,
  price,
  priceUnit,
  host,
  footer,
  photoLabel,
  linkProps,
  renderLink,
  className,
}: StayCardProps) {
  const anchorProps = {
    ...linkProps,
    className:
      'after:absolute after:inset-0 after:rounded-card focus-visible:outline-none focus-visible:after:outline-2 focus-visible:after:outline-focus',
  };
  return (
    <article
      className={cn(
        'relative flex h-full flex-col overflow-hidden rounded-card border border-line bg-panel hover:border-fg-muted',
        className,
      )}
    >
      <div className="relative">
        <PhotoPlaceholder label={photoLabel} className="aspect-[16/10]" />
        <div className="absolute inset-x-3 top-3 flex items-start justify-between gap-2">
          {source}
          {badges ? <div className="flex flex-col items-end gap-1">{badges}</div> : null}
        </div>
      </div>
      <div className="flex flex-1 flex-col gap-1 p-4">
        <p className="type-caption">{place}</p>
        <h3 className="type-body font-semibold text-fg">
          {renderLink ? (
            renderLink(href, anchorProps, title)
          ) : (
            <a href={href} {...anchorProps}>
              {title}
            </a>
          )}
        </h3>
        <p className="type-body-s text-fg-muted">{specs}</p>
        <p className="mt-1 flex items-baseline gap-1.5">
          <span className="font-mono text-[20px] leading-7 font-semibold tabular">{price}</span>
          <span className="type-caption">{priceUnit}</span>
        </p>
        <div className="mt-auto flex flex-col gap-1 pt-2 type-caption text-fg">
          {host}
          {footer}
        </div>
      </div>
    </article>
  );
}

export type PriceRow = { key: string; label: ReactNode; value: ReactNode; strong?: boolean };

export type StayPriceBoxProps = {
  /** "R$ 6.900" and "pacote Réveillon · 6 noites" (the price always shows its period). */
  amount: ReactNode;
  caption: ReactNode;
  /** Dates and guests (entrada, saída, hóspedes). */
  facts?: ReactNode;
  rows?: PriceRow[];
  total?: PriceRow;
  /** Shown under the total and never added to it (caução). */
  after?: PriceRow[];
  /** Why the dates cannot be booked, or a state (pending verification). */
  notice?: ReactNode;
  action?: ReactNode;
  note?: ReactNode;
  host?: ReactNode;
  className?: string;
};

/**
 * The price box on the stay page (board 11 · StayPriceBox, WhatsApp state): the full price with
 * fees before anything is agreed. Protected and partner states arrive with their phases.
 */
export function StayPriceBox({
  amount,
  caption,
  facts,
  rows,
  total,
  after,
  notice,
  action,
  note,
  host,
  className,
}: StayPriceBoxProps) {
  const row = (r: PriceRow) => (
    <div key={r.key} className="flex justify-between gap-4 py-2">
      <dt className={cn('type-body-s', r.strong ? 'font-semibold text-fg' : 'text-fg-strong')}>
        {r.label}
      </dt>
      <dd className="font-mono type-body-s font-semibold tabular">{r.value}</dd>
    </div>
  );
  return (
    <section
      className={cn('flex flex-col gap-4 rounded-card border border-line bg-panel p-5', className)}
    >
      <p className="flex flex-wrap items-baseline gap-x-2">
        <span className="type-value">{amount}</span>
        <span className="type-body-s text-fg-muted">{caption}</span>
      </p>
      {facts}
      {rows?.length || total ? (
        <dl className="divide-y divide-line">
          {rows?.map(row)}
          {total ? row({ ...total, strong: true }) : null}
          {after?.map(row)}
        </dl>
      ) : null}
      {notice}
      {action}
      {note ? <p className="type-caption">{note}</p> : null}
      {host ? <div className="border-t border-line pt-4">{host}</div> : null}
    </section>
  );
}

export type CalendarMonth = { year: number; month: number };

export type AvailabilityCalendarProps = {
  months: CalendarMonth[];
  /** Taken nights as [first night, check-out day) in yyyy-mm-dd. */
  blocked: { starts_on: string; ends_on: string }[];
  /** The guest's nights, highlighted. */
  selected?: { checkin: string; checkout: string } | null;
  /** First day shown as possible; earlier days are muted. */
  today: string;
  labels: {
    title: string;
    /** Seven one-letter headers, Sunday first ("D S T Q Q S S"). */
    weekdays: string[];
    /** Full names for screen readers ("domingo"…). */
    weekdayNames: string[];
    monthName: (m: CalendarMonth) => string;
    taken: string;
    selected: string;
  };
  className?: string;
};

const pad = (n: number) => String(n).padStart(2, '0');
const isoDay = (y: number, m: number, d: number) => `${y}-${pad(m)}-${pad(d)}`;

/**
 * Month grids of a stay's calendar (TP3). States are never shown by color alone: taken nights
 * are struck through and say "ocupado" to screen readers; the guest's nights say "suas datas".
 */
export function AvailabilityCalendar({
  months,
  blocked,
  selected,
  today,
  labels,
  className,
}: AvailabilityCalendarProps) {
  const taken = (day: string) => blocked.some((b) => b.starts_on <= day && day < b.ends_on);
  const chosen = (day: string) =>
    Boolean(selected && selected.checkin <= day && day < selected.checkout);
  return (
    <section className={cn('flex flex-col gap-3', className)}>
      <h2 className="type-title">{labels.title}</h2>
      <div className="grid gap-6 md:grid-cols-2">
        {months.map((m) => {
          const first = new Date(Date.UTC(m.year, m.month - 1, 1)).getUTCDay();
          const days = new Date(Date.UTC(m.year, m.month, 0)).getUTCDate();
          const cells: (number | null)[] = [
            ...Array.from({ length: first }, () => null),
            ...Array.from({ length: days }, (_, i) => i + 1),
          ];
          const weeks: (number | null)[][] = [];
          for (let i = 0; i < cells.length; i += 7) weeks.push(cells.slice(i, i + 7));
          return (
            <table
              key={`${m.year}-${m.month}`}
              className="w-full table-fixed border-separate border-spacing-1"
            >
              <caption className="pb-1 text-left type-body-s font-semibold">
                {labels.monthName(m)}
              </caption>
              <thead>
                <tr>
                  {labels.weekdays.map((d, i) => (
                    <th key={i} scope="col" className="type-caption font-normal">
                      <abbr title={labels.weekdayNames[i]} className="no-underline">
                        {d}
                      </abbr>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {weeks.map((week, w) => (
                  <tr key={w}>
                    {Array.from({ length: 7 }, (_, i) => week[i] ?? null).map((d, i) => {
                      if (d === null) return <td key={i} />;
                      const day = isoDay(m.year, m.month, d);
                      const isTaken = taken(day);
                      const isChosen = chosen(day);
                      return (
                        <td
                          key={i}
                          data-day={day}
                          data-state={isChosen ? 'selected' : isTaken ? 'taken' : 'free'}
                          className={cn(
                            'h-9 rounded-chip text-center font-mono text-[13px] tabular',
                            isChosen && 'bg-fg font-semibold text-white',
                            !isChosen && isTaken && 'bg-subtle text-fg-muted line-through',
                            !isChosen && !isTaken && day < today && 'text-disabled-text',
                          )}
                        >
                          {d}
                          {isChosen ? <span className="sr-only">, {labels.selected}</span> : null}
                          {!isChosen && isTaken ? (
                            <span className="sr-only">, {labels.taken}</span>
                          ) : null}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          );
        })}
      </div>
      <p className="flex flex-wrap gap-4 type-caption" aria-hidden="true">
        <span className="flex items-center gap-1.5">
          <span className="inline-block size-3 rounded-chip bg-fg" /> {labels.selected}
        </span>
        <span className="flex items-center gap-1.5">
          <span className="font-mono line-through">12</span> {labels.taken}
        </span>
      </p>
    </section>
  );
}
