'use client';

import { Upload } from 'lucide-react';
import { useId, useRef, useState, type DragEvent, type ReactNode } from 'react';

import { SegmentedControl } from '../components/SegmentedControl.tsx';
import { cn } from '../lib/cn.ts';

/* BO21 · Importar base CRECI: FileDropZone, ColumnMapper, DuplicateCompare, JobProgress
 * (docs/mockups/backoffice/21-prospecting-import, -states). Copy comes in as props. */

// ------------------------------------------------------------------ FileDropZone

export type FileDropZoneProps = {
  title: ReactNode; // "Arraste o CSV ou XLSX"
  chooseLabel: string; // "escolha um arquivo"
  orLabel: ReactNode; // "ou"
  limitLabel: ReactNode; // "até 25 MB"
  accept: string; // ".csv,.xlsx"
  maxBytes: number;
  file?: File | null;
  fileLabel?: (file: File) => ReactNode; // "lista.xlsx · 2,4 MB"
  error?: ReactNode;
  tooLargeLabel: ReactNode;
  wrongTypeLabel: ReactNode;
  disabled?: boolean;
  onFile: (file: File | null) => void;
};

/** Drag a file or pick one. Checks type and size before anything is sent. */
export function FileDropZone({
  title,
  chooseLabel,
  orLabel,
  limitLabel,
  accept,
  maxBytes,
  file,
  fileLabel,
  error,
  tooLargeLabel,
  wrongTypeLabel,
  disabled,
  onFile,
}: FileDropZoneProps) {
  const inputId = useId();
  const errorId = useId();
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [localError, setLocalError] = useState<ReactNode>(null);
  const extensions = accept.split(',').map((e) => e.trim().toLowerCase());

  const pick = (picked: File | undefined | null) => {
    if (!picked) return;
    const name = picked.name.toLowerCase();
    if (!extensions.some((ext) => name.endsWith(ext))) {
      setLocalError(wrongTypeLabel);
      onFile(null);
      return;
    }
    if (picked.size > maxBytes) {
      setLocalError(tooLargeLabel);
      onFile(null);
      return;
    }
    setLocalError(null);
    onFile(picked);
  };

  const onDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setOver(false);
    if (!disabled) pick(event.dataTransfer.files[0]);
  };

  const shownError = localError ?? error;
  return (
    <div>
      <div
        onDragOver={(e) => {
          e.preventDefault();
          if (!disabled) setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={onDrop}
        className={cn(
          'flex flex-col items-center gap-1 rounded-card border border-dashed px-6 py-10 text-center',
          over ? 'border-action bg-action-subtle' : 'border-line-dashed bg-surface',
          shownError ? 'border-danger' : null,
        )}
      >
        <Upload aria-hidden className="size-5 text-fg-muted" />
        <p className="type-body-s font-semibold text-fg-strong">
          {file && fileLabel ? fileLabel(file) : title}
        </p>
        <p className="type-caption text-fg-muted">
          {orLabel}{' '}
          <label
            htmlFor={inputId}
            className="cursor-pointer font-semibold text-action underline-offset-4 hover:underline focus-within:outline-2 focus-within:outline-focus"
          >
            {chooseLabel}
            <input
              ref={input}
              id={inputId}
              type="file"
              accept={accept}
              disabled={disabled}
              aria-describedby={shownError ? errorId : undefined}
              className="sr-only"
              onChange={(e) => {
                pick(e.target.files?.[0]);
                e.target.value = '';
              }}
            />
          </label>{' '}
          · {limitLabel}
        </p>
      </div>
      {shownError ? (
        <p id={errorId} role="alert" className="mt-2 type-caption text-danger">
          {shownError}
        </p>
      ) : null}
    </div>
  );
}

// ------------------------------------------------------------------ ColumnMapper

export type ColumnMapperField = { key: string; label: string; required: boolean };

export type ColumnMapperProps = {
  caption: string;
  headers: { column: string; field: string; example: string };
  columns: string[];
  samples: Record<string, string>;
  fields: ColumnMapperField[];
  mapping: Record<string, string>; // field -> column
  noneLabel: string; // "(nenhuma)"
  requiredLabel: string; // "obrigatório"
  missing: string[]; // required fields without a column
  disabled?: boolean;
  onChange: (mapping: Record<string, string>) => void;
};

/** One row per field: which column of the file feeds it, with an example value from the file. */
export function ColumnMapper({
  caption,
  headers,
  columns,
  samples,
  fields,
  mapping,
  noneLabel,
  requiredLabel,
  missing,
  disabled,
  onChange,
}: ColumnMapperProps) {
  const set = (field: string, column: string) => {
    const next = { ...mapping };
    for (const [key, value] of Object.entries(next)) {
      if (value === column && key !== field) delete next[key]; // a column feeds one field
    }
    if (column) next[field] = column;
    else delete next[field];
    onChange(next);
  };
  return (
    <div className="overflow-x-auto rounded-card border border-line">
      <table className="w-full border-collapse type-body-s">
        <caption className="sr-only">{caption}</caption>
        <thead className="bg-subtle text-left type-caption font-semibold text-fg">
          <tr>
            <th scope="col" className="px-4 py-2.5">
              {headers.field}
            </th>
            <th scope="col" className="px-4 py-2.5">
              {headers.column}
            </th>
            <th scope="col" className="px-4 py-2.5">
              {headers.example}
            </th>
          </tr>
        </thead>
        <tbody>
          {fields.map((field) => {
            const column = mapping[field.key] ?? '';
            const isMissing = missing.includes(field.key);
            const selectId = `mapper-${field.key}`;
            return (
              <tr key={field.key} className="border-t border-line">
                <th
                  scope="row"
                  className={cn('px-4 py-2 text-left font-normal', isMissing && 'text-danger')}
                >
                  <label htmlFor={selectId}>
                    {field.label}
                    {field.required ? ' *' : null}
                    {isMissing ? <span className="font-semibold"> · {requiredLabel}</span> : null}
                  </label>
                </th>
                <td className="px-4 py-2">
                  <select
                    id={selectId}
                    value={column}
                    disabled={disabled}
                    aria-invalid={isMissing || undefined}
                    onChange={(e) => set(field.key, e.target.value)}
                    className={cn(
                      'min-h-11 w-full rounded-control border bg-white px-3 type-body-s focus-visible:outline-2 focus-visible:outline-focus',
                      isMissing ? 'border-danger' : 'border-line',
                    )}
                  >
                    <option value="">{noneLabel}</option>
                    {columns.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </td>
                <td className="px-4 py-2 text-fg-muted">{column ? samples[column] || '—' : ''}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

// ------------------------------------------------------------------ DuplicateCompare

export type DuplicateSide = { title: string; rows: { label: string; value: string }[] };

export type DuplicateCompareProps = {
  name: string;
  creci: string;
  matchLabel: ReactNode; // "mesmo CRECI"
  existing: DuplicateSide;
  incoming: DuplicateSide;
  decisionLabel: string;
  options: { value: string; label: string; disabled?: boolean }[];
  value: string | null;
  disabled?: boolean;
  onChange: (value: string) => void;
};

/** The existing record next to the incoming line, and the decision for this one. */
export function DuplicateCompare({
  name,
  creci,
  matchLabel,
  existing,
  incoming,
  decisionLabel,
  options,
  value,
  disabled,
  onChange,
}: DuplicateCompareProps) {
  return (
    <article className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="type-body font-semibold text-fg-strong">{name}</h3>
          <span className="rounded-control border border-ink-700 px-1.5 type-code">{creci}</span>
          <span className="type-caption text-fg-muted">{matchLabel}</span>
        </div>
        <SegmentedControl
          label={decisionLabel}
          size="sm"
          value={value ?? ''}
          options={options.map((o) => ({
            value: o.value,
            label: o.label,
            disabled: disabled || o.disabled,
          }))}
          onValueChange={onChange}
        />
      </div>
      <div className="grid gap-3 md:grid-cols-2">
        {[existing, incoming].map((side, index) => (
          <dl
            key={side.title}
            className={cn('rounded-card border p-4', index === 1 ? 'border-action' : 'border-line')}
          >
            <p className={cn('type-eyebrow', index === 1 ? 'text-action' : 'text-fg-muted')}>
              {side.title}
            </p>
            {side.rows.map((row) => (
              <div
                key={row.label}
                className="flex justify-between gap-3 border-b border-line py-2.5 last:border-b-0"
              >
                <dt>{row.label}</dt>
                <dd className="font-semibold text-fg-strong">{row.value}</dd>
              </div>
            ))}
          </dl>
        ))}
      </div>
    </article>
  );
}

// ------------------------------------------------------------------ JobProgress

export type JobProgressProps = {
  title: ReactNode; // "Importando 11.236 registros"
  done: number;
  total: number;
  progressLabel: string; // accessible name of the bar
  detail?: ReactNode; // "6.120 de 11.236"
  tone?: 'success' | 'ink';
};

/** A labelled bar with the count in mono. */
export function JobProgress({
  title,
  done,
  total,
  progressLabel,
  detail,
  tone = 'success',
}: JobProgressProps) {
  const pct = total > 0 ? Math.min(100, Math.round((done / total) * 100)) : 0;
  return (
    <div className="flex flex-col gap-2">
      <p className="type-body-s font-semibold text-fg-strong">{title}</p>
      <div
        role="progressbar"
        aria-label={progressLabel}
        aria-valuemin={0}
        aria-valuemax={total}
        aria-valuenow={done}
        className="h-2 w-full overflow-hidden rounded-full bg-ink-100"
      >
        <div
          className={cn('h-full rounded-full', tone === 'success' ? 'bg-success' : 'bg-ink-900')}
          style={{ width: `${pct}%` }}
        />
      </div>
      {detail ? <p className="type-code text-fg-muted">{detail}</p> : null}
    </div>
  );
}
