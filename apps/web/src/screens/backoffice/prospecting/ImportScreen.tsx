'use client';

import {
  Button,
  Callout,
  Checkbox,
  DataTable,
  Input,
  Panel,
  SegmentedControl,
  StatTile,
  Stepper,
  Tooltip,
} from '@casvitta/ui';
import {
  BackofficePageHeader,
  ColumnMapper,
  DuplicateCompare,
  FileDropZone,
  JobProgress,
} from '@casvitta/ui/backoffice';
import { useQueryClient } from '@tanstack/react-query';
import Link from 'next/link';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { useEffect, useRef, useState } from 'react';

import {
  downloadImportReport,
  prospectingKeys,
  runImportStep,
  useCancelImport,
  useDecideDuplicates,
  useImportDuplicates,
  useImportJob,
  useImports,
  useImportSuggestions,
  useLinkAgency,
  useMapImport,
  useUploadImport,
  type DuplicateDecision,
  type ImportDuplicate,
  type ImportJob,
  type ImportSourceKind,
  type ImportSuggestion,
} from '@/lib/data/prospecting';
import { can, useStaffMe } from '@/lib/data/staff';
import { formatNumber } from '@/lib/format';
import { StaffApiError } from '@/lib/staff-api';

import { formatDayTime } from '../format';
import { ScrapeMatches, ScrapeRuns } from './ScrapeRuns';

/** BO21 · Importar base CRECI (docs/mockups/backoffice/21-prospecting-import, -states). */

export const IMPORT_PATH = '/prospeccao/importacao';
const MAX_MB = 25;
const SOURCES: ImportSourceKind[] = ['purchased_list', 'creci_public', 'other'];
const FIELDS = [
  'name',
  'creci',
  'creci_status',
  'city',
  'kind',
  'creci_uf',
  'email',
  'phone',
  'phone_2',
  'neighborhoods',
  'cnpj',
  'agency_name',
  'registered_year',
  'team_size',
] as const;
const REQUIRED = new Set(['name', 'creci', 'creci_status', 'city']);
const PAGE = 50;

type Step = 'file' | 'columns' | 'review' | 'import';

function stepOf(job: ImportJob | undefined, editingColumns: boolean): Step {
  if (!job || job.status === 'cancelled') return 'file';
  if (job.status === 'uploaded' || (job.status === 'mapped' && editingColumns)) return 'columns';
  if (job.status === 'mapped') return 'review';
  return 'import';
}

export function ImportScreen() {
  const t = useTranslations('backoffice.prospecting.import');
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const jobId = params.get('importacao');
  const me = useStaffMe().data;
  const canImport = can(me, 'prospecting.import');
  const job = useImportJob(jobId).data;
  const [editingColumns, setEditingColumns] = useState(false);
  const step = stepOf(job, editingColumns);

  const open = (id: string | null) => {
    setEditingColumns(false);
    router.replace(id ? `${pathname}?importacao=${id}` : pathname);
  };

  const steps: Step[] = ['file', 'columns', 'review', 'import'];
  return (
    <div className="flex flex-col gap-6">
      <div>
        <p className="type-caption text-fg-muted">
          {t('breadcrumbRoot')} › {t('breadcrumb')}
        </p>
        <BackofficePageHeader
          title={t('title')}
          description={
            job ? t('subtitle', { file: job.file_name, source: job.source_label }) : t('intro')
          }
        />
      </div>
      <Stepper
        label={t('steps.label')}
        doneLabel={t('steps.done')}
        current={step}
        steps={steps.map((key) => ({ key, label: t(`steps.${key}`) }))}
      />
      {!canImport ? <Callout tone="info">{t('readOnly')}</Callout> : null}

      {step === 'file' ? (
        <>
          {canImport ? <FileStep onUploaded={(created) => open(created.id)} /> : null}
          <History onOpen={open} />
          <ScrapeMatches />
          <ScrapeRuns />
        </>
      ) : null}
      {step === 'columns' && job ? (
        <ColumnsStep
          job={job}
          canImport={canImport}
          onMapped={() => setEditingColumns(false)}
          onCancelled={() => open(null)}
        />
      ) : null}
      {step === 'review' && job ? (
        <ReviewStep job={job} canImport={canImport} onBack={() => setEditingColumns(true)} />
      ) : null}
      {step === 'import' && job ? (
        <RunStep job={job} canImport={canImport} onNew={() => open(null)} />
      ) : null}
    </div>
  );
}

function errorText(error: unknown, fallback: string): string {
  return error instanceof StaffApiError && error.message ? error.message : fallback;
}

// ------------------------------------------------------------------ 1. file

function FileStep({ onUploaded }: { onUploaded: (job: ImportJob) => void }) {
  const t = useTranslations('backoffice.prospecting.import');
  const upload = useUploadImport();
  const [file, setFile] = useState<File | null>(null);
  const [source, setSource] = useState<ImportSourceKind>('purchased_list');
  const [note, setNote] = useState('');
  const ready = file !== null && note.trim().length >= 3;

  return (
    <Panel>
      <form
        className="flex flex-col gap-5"
        onSubmit={(event) => {
          event.preventDefault();
          if (!file || !ready) return;
          upload.mutate(
            { file, sourceKind: source, sourceLabel: note.trim() },
            { onSuccess: onUploaded },
          );
        }}
      >
        <FileDropZone
          title={t('file.title')}
          orLabel={t('file.or')}
          chooseLabel={t('file.choose')}
          limitLabel={t('file.limit', { mb: MAX_MB })}
          accept=".csv,.xlsx"
          maxBytes={MAX_MB * 1024 * 1024}
          file={file}
          fileLabel={(f) =>
            t('file.selected', {
              name: f.name,
              size: `${(f.size / (1024 * 1024)).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} MB`,
            })
          }
          tooLargeLabel={t('file.tooLarge', { mb: MAX_MB })}
          wrongTypeLabel={t('file.wrongType')}
          error={upload.error ? errorText(upload.error, t('errors.generic')) : undefined}
          disabled={upload.isPending}
          onFile={setFile}
        />
        <div className="flex flex-col gap-2">
          <span aria-hidden className="type-body-s font-semibold">
            {t('file.source')}
          </span>
          <SegmentedControl
            label={t('file.source')}
            value={source}
            options={SOURCES.map((s) => ({ value: s, label: t(`file.sources.${s}`) }))}
            onValueChange={(value) => setSource(value as ImportSourceKind)}
          />
        </div>
        <Input
          label={t('file.note')}
          placeholder={t('file.notePlaceholder')}
          help={t('file.noteHelp')}
          value={note}
          maxLength={200}
          onChange={(e) => setNote(e.target.value)}
        />
        <p className="type-caption text-fg-muted">{t('file.legal')}</p>
        <div className="flex justify-end">
          <Button type="submit" disabled={!ready || upload.isPending}>
            {upload.isPending ? t('file.sending') : t('file.continue')}
          </Button>
        </div>
      </form>
    </Panel>
  );
}

// ------------------------------------------------------------------ 2. columns

function ColumnsStep({
  job,
  canImport,
  onMapped,
  onCancelled,
}: {
  job: ImportJob;
  canImport: boolean;
  onMapped: () => void;
  onCancelled: () => void;
}) {
  const t = useTranslations('backoffice.prospecting.import');
  const map = useMapImport();
  const cancel = useCancelImport();
  const [mapping, setMapping] = useState<Record<string, string>>(() =>
    Object.keys(job.column_mapping).length ? job.column_mapping : job.suggested_mapping,
  );
  const [allSp, setAllSp] = useState(job.all_in_sao_paulo);
  const missing = FIELDS.filter((f) => REQUIRED.has(f) && !mapping[f] && !(f === 'city' && allSp));
  const fieldLabel = (f: string) => t(`columns.fields.${f}`);

  return (
    <Panel>
      <div className="flex flex-col gap-4">
        <ColumnMapper
          caption={t('columns.caption')}
          headers={{
            field: t('columns.field'),
            column: t('columns.column'),
            example: t('columns.example'),
          }}
          columns={job.detected_columns}
          samples={job.samples}
          fields={FIELDS.map((key) => ({
            key,
            label: fieldLabel(key),
            required: REQUIRED.has(key) && !(key === 'city' && allSp),
          }))}
          mapping={mapping}
          noneLabel={t('columns.none')}
          requiredLabel={t('columns.required')}
          missing={missing}
          disabled={!canImport}
          onChange={setMapping}
        />
        <Checkbox
          label={t('columns.allInSaoPaulo')}
          description={t('columns.allInSaoPauloHelp')}
          checked={allSp}
          disabled={!canImport}
          onCheckedChange={(value) => setAllSp(value === true)}
        />
        {missing.length ? (
          <Callout tone="risk">
            {missing.length === 1 && missing[0] === 'city'
              ? t('columns.missingCity')
              : t('columns.missing', { fields: missing.map(fieldLabel).join(', ') })}
          </Callout>
        ) : null}
        {map.error ? (
          <Callout tone="risk">{errorText(map.error, t('errors.generic'))}</Callout>
        ) : null}
        {canImport ? (
          <div className="flex flex-wrap justify-between gap-3">
            <Button
              variant="secondary"
              disabled={cancel.isPending}
              onClick={() => cancel.mutate(job.id, { onSuccess: onCancelled })}
            >
              {t('columns.cancel')}
            </Button>
            <Button
              disabled={missing.length > 0 || map.isPending}
              onClick={() =>
                map.mutate({ id: job.id, mapping, allInSaoPaulo: allSp }, { onSuccess: onMapped })
              }
            >
              {map.isPending ? t('columns.reviewing') : t('columns.review')}
            </Button>
          </div>
        ) : null}
      </div>
    </Panel>
  );
}

// ------------------------------------------------------------------ 3. review

const TILES = [
  { key: 'total', count: 'total', tile: 'total' },
  { key: 'valid', count: 'valid', tile: 'valid' },
  { key: 'invalid', count: 'invalid_creci', tile: 'invalid' },
  { key: 'outside', count: 'outside_sp', tile: 'outside' },
  { key: 'inactive', count: 'inactive', tile: 'inactive' },
  { key: 'duplicate', count: 'duplicate', tile: 'duplicate' },
] as const;

function ReviewTiles({ job }: { job: ImportJob }) {
  const t = useTranslations('backoffice.prospecting.import.review.tiles');
  const suppressed = job.counts.suppressed ?? 0;
  const tiles = suppressed
    ? [...TILES, { key: 'suppressed', count: 'suppressed', tile: 'suppressed' } as const]
    : TILES;
  return (
    <div className="grid gap-3 sm:grid-cols-3 xl:grid-cols-6">
      {tiles.map(({ key, count }) => (
        <StatTile
          key={key}
          attention={key === 'duplicate' && job.duplicates_pending > 0}
          label={
            <span className="inline-flex items-center gap-1">
              {t(key)}
              <Tooltip label={t(key)} content={t(`${key}Help`)} />
            </span>
          }
          value={formatNumber(job.counts[count] ?? 0)}
          caption={t(`${key}Caption`, { source: job.source_label })}
        />
      ))}
    </div>
  );
}

function ReviewStep({
  job,
  canImport,
  onBack,
}: {
  job: ImportJob;
  canImport: boolean;
  onBack: () => void;
}) {
  const t = useTranslations('backoffice.prospecting.import');
  const client = useQueryClient();
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const valid = job.counts.valid ?? 0;
  const noContact = job.counts.no_contact ?? 0;

  return (
    <div className="flex flex-col gap-6">
      <ReviewTiles job={job} />
      {noContact ? (
        <Callout tone="info">{t('review.noContact', { count: noContact })}</Callout>
      ) : null}
      <div className="grid gap-6 xl:grid-cols-[3fr_2fr]">
        <Duplicates job={job} canImport={canImport} />
        <Suggestions job={job} canImport={canImport} />
      </div>
      {error ? <Callout tone="risk">{error}</Callout> : null}
      {canImport ? (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Button variant="secondary" onClick={onBack}>
            {t('review.back')}
          </Button>
          <div className="flex flex-wrap items-center gap-3">
            {job.duplicates_pending ? (
              <span className="type-body-s text-fg-muted">
                {t('review.pending', { count: job.duplicates_pending })}
              </span>
            ) : null}
            <Button
              disabled={job.duplicates_pending > 0 || starting}
              onClick={async () => {
                setStarting(true);
                setError(null);
                try {
                  const next = await runImportStep(job.id);
                  client.setQueryData(prospectingKeys.importJob(job.id), next);
                } catch (e) {
                  setError(errorText(e, t('errors.generic')));
                } finally {
                  setStarting(false);
                }
              }}
            >
              {t('review.start', { count: valid })}
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function Pager({
  offset,
  total,
  onChange,
}: {
  offset: number;
  total: number;
  onChange: (offset: number) => void;
}) {
  const t = useTranslations('backoffice.prospecting.import.review');
  if (total <= PAGE) return null;
  return (
    <div className="flex items-center justify-between gap-3 type-caption text-fg-muted">
      <Button
        variant="secondary"
        size="sm"
        disabled={offset === 0}
        onClick={() => onChange(Math.max(0, offset - PAGE))}
      >
        {t('previous')}
      </Button>
      <span>
        {t('page', {
          from: formatNumber(offset + 1),
          to: formatNumber(Math.min(total, offset + PAGE)),
          total: formatNumber(total),
        })}
      </span>
      <Button
        variant="secondary"
        size="sm"
        disabled={offset + PAGE >= total}
        onClick={() => onChange(offset + PAGE)}
      >
        {t('next')}
      </Button>
    </div>
  );
}

function Duplicates({ job, canImport }: { job: ImportJob; canImport: boolean }) {
  const t = useTranslations('backoffice.prospecting.import.review');
  const [offset, setOffset] = useState(0);
  const total = job.counts.duplicate ?? 0;
  const list = useImportDuplicates(job.id, offset, total > 0).data;
  const decide = useDecideDuplicates();
  const client = useQueryClient();
  const refresh = () =>
    client.invalidateQueries({ queryKey: prospectingKeys.duplicates(job.id, offset) });

  const side = (item: ImportDuplicate['existing'], title: string) => ({
    title,
    rows: [
      { label: t('phone'), value: item.phone ?? t('notInformed') },
      { label: t('agency'), value: item.agency ?? t('notInformed') },
      { label: t('status'), value: t(`creciStatus.${item.creci_status}`) },
    ],
  });

  return (
    <Panel
      title={t('duplicates', { count: formatNumber(total) })}
      aside={
        canImport && total ? (
          <div className="flex gap-2">
            <Button
              variant="secondary"
              size="sm"
              disabled={decide.isPending}
              onClick={() => decide.mutate({ id: job.id, all: 'merge' }, { onSuccess: refresh })}
            >
              {t('mergeAll')}
            </Button>
            <Button
              variant="secondary"
              size="sm"
              disabled={decide.isPending}
              onClick={() =>
                decide.mutate({ id: job.id, all: 'keep_existing' }, { onSuccess: refresh })
              }
            >
              {t('keepAll')}
            </Button>
          </div>
        ) : null
      }
    >
      {total === 0 ? (
        <p className="type-body-s text-fg-muted">{t('noDuplicates')}</p>
      ) : (
        <div className="flex flex-col gap-6">
          {list?.items.map((item) => (
            <DuplicateCompare
              key={item.line}
              name={item.incoming.name}
              creci={item.incoming.creci}
              matchLabel={t(`match.${item.match_on}`, { line: item.line })}
              existing={side(item.existing, t('existing'))}
              incoming={side(item.incoming, t('incoming'))}
              decisionLabel={t('decision', { name: item.incoming.name })}
              options={(['merge', 'keep_existing', 'create_new'] as DuplicateDecision[]).map(
                (value) => ({
                  value,
                  label: t(`decisions.${value}`),
                  disabled: value === 'create_new' && !item.can_create_new,
                }),
              )}
              value={item.decision ?? null}
              disabled={!canImport || decide.isPending}
              onChange={(value) =>
                decide.mutate(
                  {
                    id: job.id,
                    items: [{ line: item.line, decision: value as DuplicateDecision }],
                  },
                  { onSuccess: refresh },
                )
              }
            />
          ))}
          <Pager offset={offset} total={total} onChange={setOffset} />
        </div>
      )}
    </Panel>
  );
}

function Suggestions({ job, canImport }: { job: ImportJob; canImport: boolean }) {
  const t = useTranslations('backoffice.prospecting.import.review');
  const [offset, setOffset] = useState(0);
  const query = useImportSuggestions(job.id, offset, true);
  const link = useLinkAgency();
  const client = useQueryClient();
  const items = query.data?.items ?? [];
  const toggle = (row: ImportSuggestion) =>
    link.mutate(
      { id: job.id, line: row.line, accept: !row.accepted },
      {
        onSuccess: () =>
          client.invalidateQueries({ queryKey: prospectingKeys.suggestions(job.id, offset) }),
      },
    );

  return (
    <Panel title={t('suggestions')}>
      <DataTable
        caption={t('suggestionsCaption')}
        rows={items}
        rowKey={(row) => row.line}
        empty={<p className="type-body-s text-fg-muted">{t('suggestionsEmpty')}</p>}
        columns={[
          {
            key: 'broker',
            header: t('broker'),
            cell: (row) => `${row.name} · PF`,
          },
          {
            key: 'agency',
            header: t('suggestedAgency'),
            cell: (row) => `${row.agency_name} · ${row.agency_creci.replace(/^CRECI-\w+ /, '')}`,
          },
          { key: 'why', header: t('why'), cell: (row) => t(`reasons.${row.reason}`) },
          {
            key: 'action',
            header: <span className="sr-only">{t('link')}</span>,
            cell: (row) =>
              canImport ? (
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={link.isPending}
                  aria-label={
                    row.accepted
                      ? t('unlinkLabel', { name: row.name })
                      : t('linkLabel', { name: row.name, agency: row.agency_name })
                  }
                  onClick={() => toggle(row)}
                >
                  {row.accepted ? t('unlink') : t('link')}
                </Button>
              ) : row.accepted ? (
                t('linked')
              ) : null,
          },
        ]}
      />
      <Pager offset={offset} total={query.data?.total ?? 0} onChange={setOffset} />
    </Panel>
  );
}

// ------------------------------------------------------------------ 4. import

function RunStep({
  job,
  canImport,
  onNew,
}: {
  job: ImportJob;
  canImport: boolean;
  onNew: () => void;
}) {
  const t = useTranslations('backoffice.prospecting.import.run');
  const tErrors = useTranslations('backoffice.prospecting.import.errors');
  const client = useQueryClient();
  const driving = useRef(false);
  const [error, setError] = useState<string | null>(null);
  const alive = useRef(true);
  useEffect(
    () => () => {
      alive.current = false;
    },
    [],
  );

  // The server works in steps of about 20 s; this page keeps calling until the job leaves
  // "running". Two tabs never import twice: the server serialises the steps of one job.
  useEffect(() => {
    if (!canImport || job.status !== 'running' || driving.current) return;
    driving.current = true;
    void (async () => {
      let current = job;
      try {
        while (alive.current && current.status === 'running') {
          current = await runImportStep(current.id);
          client.setQueryData(prospectingKeys.importJob(current.id), current);
        }
      } catch (e) {
        setError(errorText(e, tErrors('generic')));
      } finally {
        driving.current = false;
        void client.invalidateQueries({ queryKey: prospectingKeys.imports });
      }
    })();
  }, [canImport, client, job, tErrors]);

  const resume = async () => {
    setError(null);
    try {
      const next = await runImportStep(job.id);
      client.setQueryData(prospectingKeys.importJob(job.id), next);
    } catch (e) {
      setError(errorText(e, tErrors('generic')));
    }
  };
  const total = job.to_process;
  const done = job.processed_rows;

  return (
    <Panel>
      <div className="flex flex-col gap-4">
        {job.status === 'failed' ? (
          <Callout tone="risk" title={t('failedTitle')}>
            {t('failed', {
              done: formatNumber(done),
              total: formatNumber(total),
              next: formatNumber(done + 1),
              reason: t(`reasons.${job.error ?? 'unexpected'}`),
            })}
          </Callout>
        ) : job.status === 'completed' ? (
          <Callout tone="info" title={t('doneTitle')}>
            {t('done', { count: done })}
          </Callout>
        ) : (
          <>
            <JobProgress
              title={t('title', { count: total })}
              progressLabel={t('progressLabel')}
              done={done}
              total={total}
              detail={t('detail', { done: formatNumber(done), total: formatNumber(total) })}
            />
            <p className="type-caption text-fg-muted">{t('keepOpen')}</p>
          </>
        )}
        {error ? <Callout tone="risk">{error}</Callout> : null}
        <div className="flex flex-wrap gap-3">
          {job.status === 'failed' && canImport ? (
            <Button onClick={resume}>{t('resume')}</Button>
          ) : null}
          {job.status !== 'running' ? (
            <Button variant="secondary" onClick={() => void downloadImportReport(job.id)}>
              {t('report')}
            </Button>
          ) : null}
          {job.status === 'completed' ? (
            <Button variant="secondary" onClick={onNew}>
              {t('newImport')}
            </Button>
          ) : null}
        </div>
      </div>
    </Panel>
  );
}

// ------------------------------------------------------------------ history

function History({ onOpen }: { onOpen: (id: string) => void }) {
  const t = useTranslations('backoffice.prospecting.import.history');
  const jobs = useImports().data ?? [];
  return (
    <Panel title={t('title')}>
      <DataTable
        caption={t('caption')}
        rows={jobs}
        rowKey={(job) => job.id}
        empty={<p className="type-body-s text-fg-muted">{t('empty')}</p>}
        columns={[
          {
            key: 'file',
            header: t('file'),
            cell: (job) => (
              <Link
                href={`${IMPORT_PATH}?importacao=${job.id}`}
                aria-label={t('open', { file: job.file_name })}
                onClick={(e) => {
                  e.preventDefault();
                  onOpen(job.id);
                }}
                className="font-semibold text-action underline-offset-4 hover:underline"
              >
                {job.file_name}
              </Link>
            ),
          },
          { key: 'source', header: t('source'), cell: (job) => job.source_label },
          {
            key: 'rows',
            header: t('rows'),
            numeric: true,
            cell: (job) => formatNumber(job.total_rows),
          },
          { key: 'status', header: t('status'), cell: (job) => t(`statuses.${job.status}`) },
          { key: 'by', header: t('by'), cell: (job) => job.created_by ?? '—' },
          { key: 'when', header: t('when'), cell: (job) => formatDayTime(job.created_at) },
        ]}
      />
    </Panel>
  );
}
