import type { Meta, StoryObj } from '@storybook/react-vite';
import { useState } from 'react';

import { Button } from '../components/Button.tsx';
import { Callout } from '../components/Callout.tsx';
import { Checkbox } from '../components/Checkbox.tsx';
import { Input } from '../components/Input.tsx';
import { Panel } from '../components/Panel.tsx';
import { SegmentedControl } from '../components/SegmentedControl.tsx';
import { StatTile } from '../components/StatTile.tsx';
import { Stepper } from '../components/Stepper.tsx';
import { BackofficePageHeader } from './BackofficeShell.tsx';
import { ColumnMapper, DuplicateCompare, FileDropZone, JobProgress } from './ProspectImport.tsx';
import { Frame } from './story-frame.tsx';

const meta = {
  title: 'Backoffice/BO21 · Importação CRECI',
  parameters: { layout: 'fullscreen' },
} satisfies Meta;
export default meta;
type Story = StoryObj<typeof meta>;

// Demo data (is_demo) from docs/mockups/backoffice/21-prospecting-import.
const STEPS = [
  { key: 'file', label: 'Arquivo' },
  { key: 'columns', label: 'Colunas' },
  { key: 'review', label: 'Revisão' },
  { key: 'import', label: 'Importar' },
];

function Page({
  step,
  readOnly,
  children,
}: {
  step: string;
  readOnly?: boolean;
  children: React.ReactNode;
}) {
  return (
    <Frame current="prospectingImport">
      <div className="flex flex-col gap-6">
        <div>
          <p className="type-caption text-fg-muted">Prospecção › Importação</p>
          <BackofficePageHeader
            title="Importar base CRECI"
            description="Lista CRECI-SP nov/2026.xlsx · fonte: Lista comprada"
          />
        </div>
        <Stepper label="Passos da importação" doneLabel="concluído" current={step} steps={STEPS} />
        {readOnly ? (
          <Callout tone="info">
            Seu papel vê as importações, mas não importa. Quem importa: Admin e Operações.
          </Callout>
        ) : null}
        {children}
      </div>
    </Frame>
  );
}

function FileStep() {
  const [file, setFile] = useState<File | null>(null);
  const [source, setSource] = useState('purchased_list');
  return (
    <Panel>
      <div className="flex flex-col gap-5">
        <FileDropZone
          title="Arraste o CSV ou XLSX"
          orLabel="ou"
          chooseLabel="escolha um arquivo"
          limitLabel="até 25 MB"
          accept=".csv,.xlsx"
          maxBytes={25 * 1024 * 1024}
          file={file}
          fileLabel={(f) => `${f.name} · ${(f.size / 1024 / 1024).toFixed(1)} MB`}
          tooLargeLabel="O arquivo passa de 25 MB. Divida em partes menores."
          wrongTypeLabel="Envie um arquivo CSV ou XLSX."
          onFile={setFile}
        />
        <SegmentedControl
          label="Fonte"
          value={source}
          onValueChange={setSource}
          options={[
            { value: 'purchased_list', label: 'Lista comprada' },
            { value: 'creci_public', label: 'Consulta CRECI-SP' },
            { value: 'other', label: 'Outro' },
          ]}
        />
        <Input label="Observação" defaultValue="Lista adquirida em nov/2026, contrato 112" />
        <p className="type-caption text-fg-muted">
          Prospecção B2B por legítimo interesse; opt-out em toda mensagem.
        </p>
        <div className="flex justify-end">
          <Button disabled={!file}>Continuar</Button>
        </div>
      </div>
    </Panel>
  );
}

export const Arquivo: Story = {
  render: () => (
    <Page step="file">
      <FileStep />
    </Page>
  ),
};

const COLUMNS = ['NOME_COMPLETO', 'NUM_CRECI', 'TIPO', 'SIT', 'DOC_PJ', 'FONE1'];
const SAMPLES = {
  NOME_COMPLETO: 'Marina Okada',
  NUM_CRECI: '214583',
  TIPO: 'F',
  SIT: 'ATIVO',
  DOC_PJ: '',
  FONE1: '11 9····-··42',
};
const FIELDS = [
  { key: 'name', label: 'nome', required: true },
  { key: 'creci', label: 'CRECI', required: true },
  { key: 'kind', label: 'tipo (PF/PJ)', required: false },
  { key: 'creci_status', label: 'situação', required: true },
  { key: 'cnpj', label: 'CNPJ', required: false },
  { key: 'phone', label: 'telefone', required: false },
  { key: 'city', label: 'cidade', required: true },
];

function ColumnsError() {
  const [mapping, setMapping] = useState<Record<string, string>>({
    name: 'NOME_COMPLETO',
    creci: 'NUM_CRECI',
    kind: 'TIPO',
    creci_status: 'SIT',
    cnpj: 'DOC_PJ',
    phone: 'FONE1',
  });
  const [allSp, setAllSp] = useState(false);
  const missing = !mapping.city && !allSp ? ['city'] : [];
  return (
    <Panel>
      <div className="flex flex-col gap-4">
        <ColumnMapper
          caption="Colunas do arquivo e campos da Casvitta"
          headers={{ field: 'Campo', column: 'Coluna do arquivo', example: 'Exemplo' }}
          columns={COLUMNS}
          samples={SAMPLES}
          fields={FIELDS.map((f) => ({
            ...f,
            required: f.required && !(f.key === 'city' && allSp),
          }))}
          mapping={mapping}
          noneLabel="(nenhuma)"
          requiredLabel="obrigatório"
          missing={missing}
          onChange={setMapping}
        />
        <Checkbox
          label="Todos são de São Paulo"
          description="Marque se a lista já veio filtrada pela cidade de São Paulo."
          checked={allSp}
          onCheckedChange={(v) => setAllSp(v === true)}
        />
        {missing.length ? (
          <Callout tone="risk">
            Falta mapear cidade. Escolha a coluna do arquivo com a cidade, ou marque “Todos são de
            São Paulo” se a lista já veio filtrada.
          </Callout>
        ) : null}
        <div className="flex justify-between">
          <Button variant="secondary">Cancelar importação</Button>
          <Button disabled={missing.length > 0}>Revisar</Button>
        </div>
      </div>
    </Panel>
  );
}

export const ColunasComErro: Story = {
  name: 'Colunas · erro de validação',
  render: () => (
    <Page step="columns">
      <ColumnsError />
    </Page>
  ),
};

const TILES = [
  ['Linhas', '18.420', 'lista CRECI-SP nov/2026'],
  ['Válidas', '11.236', 'prontas para importar'],
  ['CRECI inválido', '312', 'formato ou dígito'],
  ['Fora de São Paulo', '4.908', 'excluídas'],
  ['Inativos', '1.771', 'excluídos'],
  ['Duplicadas', '193', 'decidir abaixo'],
] as const;

function Review({ readOnly }: { readOnly?: boolean }) {
  const [decision, setDecision] = useState<string | null>('merge');
  return (
    <div className="flex flex-col gap-6">
      <div className="grid gap-3 sm:grid-cols-3 xl:grid-cols-6">
        {TILES.map(([label, value, caption]) => (
          <StatTile
            key={label}
            label={label}
            value={value}
            caption={caption}
            attention={label === 'Duplicadas'}
          />
        ))}
      </div>
      <div className="grid gap-6 xl:grid-cols-[3fr_2fr]">
        <Panel
          title="Duplicadas · 193"
          aside={
            readOnly ? null : (
              <div className="flex gap-2">
                <Button variant="secondary" size="sm">
                  Mesclar todas
                </Button>
                <Button variant="secondary" size="sm">
                  Manter existentes
                </Button>
              </div>
            )
          }
        >
          <DuplicateCompare
            name="André Kato"
            creci="CRECI-SP 176.330-F"
            matchLabel="mesmo CRECI"
            existing={{
              title: 'Existente',
              rows: [
                { label: 'Telefone', value: '(11) 9····-··18' },
                { label: 'Imobiliária', value: 'Paineira' },
                { label: 'Situação', value: 'Ativo' },
              ],
            }}
            incoming={{
              title: 'Novo',
              rows: [
                { label: 'Telefone', value: '(11) 9····-··18' },
                { label: 'Imobiliária', value: 'Não informado' },
                { label: 'Situação', value: 'Ativo' },
              ],
            }}
            decisionLabel="O que fazer com André Kato"
            options={[
              { value: 'merge', label: 'Mesclar' },
              { value: 'keep_existing', label: 'Manter existente' },
              { value: 'create_new', label: 'Criar novo', disabled: true },
            ]}
            value={decision}
            disabled={readOnly}
            onChange={setDecision}
          />
        </Panel>
        <Panel title="PF ligado a PJ · sugestões">
          <ul className="flex flex-col type-body-s">
            {[
              ['André Kato · PF', 'Imobiliária Paineira · 31.902-J', 'mesmo telefone comercial'],
              ['Sofia Mendes · PF', 'Imobiliária Paineira · 31.902-J', 'mesmo domínio de e-mail'],
              ['Caio Freitas · PF', 'Cedro Imóveis · 28.115-J', 'nome da imobiliária igual'],
            ].map(([broker, agency, why]) => (
              <li
                key={broker}
                className="grid grid-cols-[1fr_1fr_1fr_auto] items-center gap-3 border-t border-line py-3 first:border-t-0"
              >
                <span>{broker}</span>
                <span>{agency}</span>
                <span className="text-fg-muted">{why}</span>
                {readOnly ? null : (
                  <Button variant="secondary" size="sm">
                    Ligar
                  </Button>
                )}
              </li>
            ))}
          </ul>
        </Panel>
      </div>
      {readOnly ? null : (
        <div className="flex justify-between">
          <Button variant="secondary">Voltar</Button>
          <Button>Importar 11.236 registros</Button>
        </div>
      )}
    </div>
  );
}

export const Revisao: Story = {
  name: 'Revisão (tela principal)',
  render: () => (
    <Page step="review">
      <Review />
    </Page>
  ),
};

export const RevisaoLeitura: Story = {
  name: 'Revisão · papel Leitura (sem ações)',
  render: () => (
    <Page step="review" readOnly>
      <Review readOnly />
    </Page>
  ),
};

export const Importando: Story = {
  render: () => (
    <Page step="import">
      <Panel>
        <div className="flex flex-col gap-4">
          <JobProgress
            title="Importando 11.236 registros"
            progressLabel="Progresso da importação"
            done={6120}
            total={11236}
            detail="6.120 de 11.236"
          />
          <p className="type-caption text-fg-muted">
            Deixe esta página aberta até terminar. Se fechar, volte aqui e continue de onde parou.
          </p>
        </div>
      </Panel>
    </Page>
  ),
};

export const Falha: Story = {
  name: 'Falha · retomar',
  render: () => (
    <Page step="import">
      <Panel>
        <div className="flex flex-col gap-4">
          <Callout tone="risk" title="Importação interrompida">
            A importação parou em 6.120 de 11.236 (conexão com o banco). Os 6.120 já salvos estão na
            base; nada foi duplicado. Retomar continua do registro 6.121.
          </Callout>
          <div className="flex gap-3">
            <Button>Retomar importação</Button>
            <Button variant="secondary">Baixar relatório</Button>
          </div>
        </div>
      </Panel>
    </Page>
  ),
};

export const Concluida: Story = {
  name: 'Concluída',
  render: () => (
    <Page step="import">
      <Panel>
        <div className="flex flex-col gap-4">
          <Callout tone="info" title="Importação concluída">
            11.236 registros salvos na base. O enriquecimento e as notas P e E chegam na próxima
            rodada da noite.
          </Callout>
          <div className="flex gap-3">
            <Button variant="secondary">Baixar relatório</Button>
            <Button variant="secondary">Nova importação</Button>
          </div>
        </div>
      </Panel>
    </Page>
  ),
};
