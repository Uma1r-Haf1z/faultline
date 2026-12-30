import React, { useEffect, useRef, useState } from 'react';
import { FileUp } from 'lucide-react';
import { FaultlineAPI, type CsvImportResult } from '../api/client';
import type { RoleType, TopologyNode } from '../types/faultline';

interface Props {
  role: RoleType;
  nodes: TopologyNode[];
  onImported: (result: CsvImportResult) => void;
  onClose: () => void;
}

const field =
  'mt-1 w-full rounded-lg border border-white/[0.12] bg-[#17171C] px-3 py-2 text-sm text-[#F4F4F5] focus:outline-none focus:border-[#E5D5B7]';

export function ImportCsvDialog({ role, nodes, onImported, onClose }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState<CsvImportResult | null>(null);

  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);

  const label = (id: string) => nodes.find((n) => n.id === id)?.label ?? id;

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setBusy(true);
    setError('');
    try {
      const imported = await FaultlineAPI.importCsv(
        {
          title: String(data.get('title')),
          severity: String(data.get('severity')),
          csv_text: await (data.get('file') as File).text(),
        },
        role
      );
      onImported(imported);
      setResult(imported);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function downloadTemplate() {
    setError('');
    try {
      const url = URL.createObjectURL(await FaultlineAPI.csvTemplate(role));
      Object.assign(document.createElement('a'), { href: url, download: 'faultline-template.csv' }).click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <dialog
      ref={dialog}
      aria-labelledby="import-title"
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) onClose();
      }}
      className="m-auto w-[min(520px,calc(100vw-2rem))] rounded-xl border border-white/[0.12] bg-[#111115] p-5 text-[#D4D4D8] backdrop:bg-black/75"
    >
      <h2 id="import-title" className="text-lg font-semibold text-[#F4F4F5]">
        {result ? 'Your data has been analysed' : 'Import your own telemetry'}
      </h2>
      {error && (
        <p role="alert" className="mt-3 text-sm text-[#F0A3A3]">
          {error}
        </p>
      )}
      {result ? (
        <div className="mt-3 space-y-3 text-sm">
          <p>
            Most likely cause: <strong className="text-[#E5D5B7]">{label(result.incident.root_cause_node)}</strong>
            {result.estimated.includes(result.incident.root_cause_node) &&
              '. This signal was not in your file, so add its readings to confirm it.'}
          </p>
          {result.beyond_calibration.length > 0 && (
            <p className="text-[#F0A3A3]">
              Treat this with care. These readings go beyond what Faultline was calibrated on:{' '}
              {result.beyond_calibration.map(label).join(', ')}.
            </p>
          )}
          {result.estimated.length > 0 && (
            <p>Not in your file, so estimated from the signals that were: {result.estimated.map(label).join(', ')}.</p>
          )}
          {result.ignored_columns.length > 0 && <p>Columns not used: {result.ignored_columns.join(', ')}.</p>}
          <button type="button" onClick={onClose} className="rounded-lg bg-[#E5D5B7] px-4 py-2 font-semibold text-[#111115]">
            See the analysis
          </button>
        </div>
      ) : (
        <form onSubmit={submit} className="mt-3 space-y-4 text-sm">
          <p>
            Use one column per signal and one row per reading, oldest first, with 20 to 2,000 rows.{' '}
            <button type="button" onClick={() => void downloadTemplate()} className="text-[#E5D5B7] underline underline-offset-2">
              Download a template
            </button>
          </p>
          <label className="block">
            Name
            <input name="title" required minLength={4} maxLength={160} placeholder="Rack 4 slowdown" className={field} />
          </label>
          <label className="block">
            Severity
            <select name="severity" defaultValue="high" className={field}>
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
              <option value="critical">Critical</option>
            </select>
          </label>
          <label className="block">
            CSV file
            <input name="file" type="file" accept=".csv,text/csv" required className={field} />
          </label>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={onClose} disabled={busy} className="rounded-lg border border-white/[0.12] px-4 py-2">
              Cancel
            </button>
            <button disabled={busy} className="inline-flex items-center gap-2 rounded-lg bg-[#E5D5B7] px-4 py-2 font-semibold text-[#111115] disabled:opacity-60">
              <FileUp className="h-4 w-4" aria-hidden="true" />
              {busy ? 'Analysing…' : 'Analyse'}
            </button>
          </div>
        </form>
      )}
    </dialog>
  );
}
