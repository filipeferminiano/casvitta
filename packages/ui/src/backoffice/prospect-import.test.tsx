import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { describe, expect, it, vi } from 'vitest';

import { ColumnMapper, DuplicateCompare, FileDropZone, JobProgress } from './ProspectImport.tsx';

const dropZone = (onFile = vi.fn()) => (
  <FileDropZone
    title="Arraste o CSV ou XLSX"
    orLabel="ou"
    chooseLabel="escolha um arquivo"
    limitLabel="até 1 MB"
    accept=".csv,.xlsx"
    maxBytes={1024}
    tooLargeLabel="O arquivo passa de 1 MB."
    wrongTypeLabel="Envie um arquivo CSV ou XLSX."
    onFile={onFile}
  />
);

describe('FileDropZone', () => {
  it('takes a CSV chosen with the keyboard-reachable picker', async () => {
    const onFile = vi.fn();
    render(dropZone(onFile));
    const input = screen.getByLabelText('escolha um arquivo');
    await userEvent.upload(input, new File(['Nome;CRECI'], 'lista.csv', { type: 'text/csv' }));
    expect(onFile).toHaveBeenCalledWith(expect.objectContaining({ name: 'lista.csv' }));
  });

  it('refuses a big file before sending it', async () => {
    const onFile = vi.fn();
    render(dropZone(onFile));
    await userEvent.upload(
      screen.getByLabelText('escolha um arquivo'),
      new File(['x'.repeat(2048)], 'lista.csv', { type: 'text/csv' }),
    );
    expect(onFile).toHaveBeenLastCalledWith(null);
    expect(screen.getByRole('alert')).toHaveTextContent('O arquivo passa de 1 MB.');
  });
});

describe('ColumnMapper', () => {
  function Harness() {
    const [mapping, setMapping] = useState<Record<string, string>>({ name: 'NOME' });
    return (
      <ColumnMapper
        caption="Colunas"
        headers={{ field: 'Campo', column: 'Coluna do arquivo', example: 'Exemplo' }}
        columns={['NOME', 'CIDADE']}
        samples={{ NOME: 'Marina Okada', CIDADE: 'São Paulo' }}
        fields={[
          { key: 'name', label: 'nome', required: true },
          { key: 'city', label: 'cidade', required: true },
        ]}
        mapping={mapping}
        noneLabel="(nenhuma)"
        requiredLabel="obrigatório"
        missing={mapping.city ? [] : ['city']}
        onChange={setMapping}
      />
    );
  }

  it('marks a missing required field and fills the example once chosen', async () => {
    render(<Harness />);
    const city = screen.getByRole('combobox', { name: /cidade/ });
    expect(city).toHaveAttribute('aria-invalid', 'true');
    expect(screen.getByText(/obrigatório/)).toBeInTheDocument();
    await userEvent.selectOptions(city, 'CIDADE');
    expect(city).not.toHaveAttribute('aria-invalid');
    expect(screen.getByText('São Paulo')).toBeInTheDocument();
  });

  it('uses each column for one field only', async () => {
    render(<Harness />);
    await userEvent.selectOptions(screen.getByRole('combobox', { name: /cidade/ }), 'NOME');
    expect(screen.getByRole('combobox', { name: /nome/ })).toHaveValue('');
  });
});

describe('DuplicateCompare', () => {
  it('offers the decisions and keeps "Criar novo" off for a CRECI match', async () => {
    const onChange = vi.fn();
    render(
      <DuplicateCompare
        name="André Kato"
        creci="CRECI-SP 176.330-F"
        matchLabel="mesmo CRECI"
        existing={{ title: 'Existente', rows: [{ label: 'Imobiliária', value: 'Paineira' }] }}
        incoming={{ title: 'Novo', rows: [{ label: 'Imobiliária', value: 'Não informado' }] }}
        decisionLabel="O que fazer com André Kato"
        options={[
          { value: 'merge', label: 'Mesclar' },
          { value: 'keep_existing', label: 'Manter existente' },
          { value: 'create_new', label: 'Criar novo', disabled: true },
        ]}
        value={null}
        onChange={onChange}
      />,
    );
    expect(screen.getByRole('radio', { name: 'Criar novo' })).toBeDisabled();
    await userEvent.click(screen.getByRole('radio', { name: 'Mesclar' }));
    expect(onChange).toHaveBeenCalledWith('merge');
    expect(screen.getByText('Paineira')).toBeInTheDocument();
  });
});

describe('JobProgress', () => {
  it('exposes the count to assistive tech', () => {
    render(
      <JobProgress
        title="Importando 11.236 registros"
        progressLabel="Progresso da importação"
        done={6120}
        total={11236}
        detail="6.120 de 11.236"
      />,
    );
    const bar = screen.getByRole('progressbar', { name: 'Progresso da importação' });
    expect(bar).toHaveAttribute('aria-valuenow', '6120');
    expect(bar).toHaveAttribute('aria-valuemax', '11236');
  });
});
