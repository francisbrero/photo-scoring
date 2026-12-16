import { useState } from 'react';
import { CheckCircle2, Cpu, Download, LoaderCircle, Trash2 } from 'lucide-react';
import type { ModelSetup } from '../hooks/useLocalAI';

const devices = { cpu: 'CPU', mps: 'Apple GPU', cuda: 'NVIDIA GPU' };
const stages = {
  runtime: 'Installing the AI libraries…',
  model: 'Downloading Qwen…',
  checking: 'Checking the model and libraries…',
  stopping: 'Stopping setup…',
};

interface Props {
  setup: ModelSetup;
  settings?: boolean;
  busy?: boolean;
}

export function LocalModel({ setup, settings = false, busy = false }: Props) {
  const { status, pending, error, update } = setup;
  const [confirm, setConfirm] = useState(false);
  const state = status?.state;
  const installed = state === 'ready';
  const downloading = state === 'installing';
  const device = status?.device && devices[status.device];
  const progress = status && status.downloaded / status.total;
  const message = error || status?.error;
  const label = status?.error
    ? 'Retry setup'
    : progress === 1
      ? 'Set up Local AI'
      : progress
        ? 'Resume download'
        : 'Download Local AI';
  const removing = settings && status?.can_remove && !downloading && confirm;

  return (
    <section
      aria-label="Local AI setup"
      className={`rounded-xl border text-sm ${installed && !settings ? 'border-transparent' : 'p-4 border-gray-700 bg-gray-900'}`}
    >
      <div className="flex items-center flex-wrap gap-3">
        <div className="flex-1 min-w-[215px]">
          <div className="flex items-center gap-2 font-medium">
            {installed ? (
              <CheckCircle2 className="text-emerald-300" size={16} />
            ) : downloading || pending ? (
              <LoaderCircle size={16} className="animate-spin text-violet-300" />
            ) : (
              <Cpu size={17} className="text-violet-300" />
            )}
            {settings ? 'Local AI' : 'Qwen3-VL 2B'}
            {installed && (
              <span className="text-gray-400 font-normal">Ready · {device} · No uploads</span>
            )}
          </div>
          {downloading && status?.stage ? (
            <p className="mt-1 text-gray-300" role="status">
              {stages[status.stage]}
            </p>
          ) : !status ? (
            <p className="text-gray-400 mt-1">Checking installation…</p>
          ) : !installed ? (
            <p className="leading-relaxed text-gray-300 mt-1">
              {settings && 'Qwen3-VL 2B reviews and ranks photos offline. '}
              {progress === 1
                ? 'Your model is on disk. Set up the supporting libraries to use it here.'
                : 'One-time download of 4.3 GB of weights plus AI libraries. Your photos stay on this device.'}
            </p>
          ) : settings ? (
            <p className="text-gray-400 mt-1 leading-relaxed">
              Qwen3-VL 2B writes critiques and supplies half of each aesthetic rating. Local
              estimates supply the other half and all technical ratings.
            </p>
          ) : null}
        </div>
        {downloading ? (
          <button
            type="button"
            className="control"
            disabled={pending || status?.stage === 'stopping'}
            onClick={() => update('cancel')}
          >
            Cancel setup
          </button>
        ) : !status && error ? (
          <button type="button" className="control" onClick={() => update()}>
            Try again
          </button>
        ) : !installed && status && !removing ? (
          <button
            type="button"
            className="control primary"
            disabled={pending}
            onClick={() => update('install')}
          >
            <Download size={15} />
            {label}
          </button>
        ) : null}
        {settings && status?.can_remove && !downloading && !confirm && (
          <button
            type="button"
            title="Remove Local AI"
            className="tool"
            disabled={busy || pending || status.in_use}
            onClick={() => setConfirm(true)}
          >
            <Trash2 size={16} />
          </button>
        )}
      </div>
      {status && downloading && status.stage === 'model' && (
        <div className="mt-3 flex items-center gap-3">
          <progress
            aria-label="Model download"
            className="h-1.5 flex-1 accent-violet-300 rounded"
            value={status.downloaded}
            max={status.total}
          />
          <span className="tabular-nums text-gray-400 text-xs">
            {(status.downloaded / 1e9).toFixed(2)} / {(status.total / 1e9).toFixed(2)} GB
          </span>
        </div>
      )}
      {removing && (
        <div className="mt-3 space-y-3">
          <p>
            Remove the app’s AI libraries and the Qwen download shared with the CLI? Your photos and
            saved reviews will stay.
          </p>
          <div className="flex gap-2">
            <button
              type="button"
              className="control"
              disabled={pending}
              onClick={() => setConfirm(false)}
            >
              Keep files
            </button>
            <button
              type="button"
              className="control text-rose-300!"
              disabled={pending || busy || status.in_use}
              onClick={() => {
                setConfirm(false);
                void update('remove');
              }}
            >
              Remove download
            </button>
          </div>
        </div>
      )}
      {message && (
        <p role="alert" className="mt-2 text-rose-300">
          {message}
        </p>
      )}
    </section>
  );
}
