import { useEffect, useState } from 'react';
import { CheckCircle2, Cpu, Download, LoaderCircle, Trash2 } from 'lucide-react';
import type { ModelSetup } from '../hooks/useLocalAI';

const devices = { cpu: 'CPU', mps: 'Apple GPU', cuda: 'NVIDIA GPU' };
const models = {
  qwen: {
    name: 'Local AI',
    heading: 'Qwen3-VL 2B',
    settings: 'Local AI',
    intro: 'Qwen3-VL 2B reviews and ranks photos offline.',
    download: '4.3 GB of weights plus AI libraries',
    details:
      'Qwen3-VL 2B writes critiques and supplies half of each aesthetic rating. Local estimates supply the other half and all technical ratings.',
    remove:
      'Remove the app’s AI libraries and the Qwen download shared with the CLI? Your photos and saved reviews will stay.',
  },
  siglip: {
    name: 'SigLIP',
    heading: 'SigLIP',
    settings: 'Local AI · SigLIP',
    intro: 'Travel editor uses SigLIP and Apple Vision on this Mac.',
    download: 'about 1.72 GB plus supporting libraries',
    details:
      'Choose Travel editor · SigLIP in Triage to shortlist travel photos on Apple silicon. Requires macOS 15 or later. Your library scores stay unchanged.',
    remove:
      'Remove SigLIP and its libraries? The CLI shares this model. Your photos, saved reviews and other models will stay.',
  },
  curator: {
    name: 'Curator',
    heading: 'Curator',
    settings: 'Local AI · Curator',
    intro: 'Curator ranks photos in Triage on your CPU. It works independently of Qwen.',
    download: 'about 310 MB plus supporting libraries',
    details:
      'Choose Curator in Triage to rank photos offline with CLIP ViT-L/14 and the AVA+Logos aesthetic predictor. Your library scores stay unchanged.',
    remove:
      'Remove Curator’s libraries and its model shared with the CLI? Your photos, saved choices and Qwen files will stay.',
  },
};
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
  const curator = setup.model === 'curator';
  const model = models[setup.model];
  const prefix = setup.model === 'qwen' ? '' : `${model.name} `;
  const [confirm, setConfirm] = useState(false);
  // A worker can fail to start after the last installation check.
  useEffect(() => {
    if (settings) void update();
  }, [settings, update]);
  const state = status?.state;
  const installed = state === 'ready';
  const downloading = state === 'installing';
  const device = status?.device && devices[status.device];
  const progress = status && status.total > 0 ? status.downloaded / status.total : 0;
  const message = error || status?.error;
  const label = status?.error
    ? `Retry ${prefix}setup`
    : progress === 1
      ? `Set up ${model.name}`
      : progress
        ? `Resume ${prefix}download`
        : `Download ${model.name}`;
  const removing = settings && status?.can_remove && !downloading && confirm;

  return (
    <section
      aria-label={`${model.name} setup`}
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
            {settings ? model.settings : model.heading}
            {installed && (
              <span className="text-gray-400 font-normal">Ready · {device} · No uploads</span>
            )}
          </div>
          {downloading && status?.stage ? (
            <p className="mt-1 text-gray-300" role="status">
              {prefix && status.stage === 'model' ? `Downloading ${model.name}…` : stages[status.stage]}
            </p>
          ) : !status ? (
            !error && <p className="text-gray-400 mt-1">Checking installation…</p>
          ) : status.unsupported_reason ? (
            <p className="leading-relaxed text-gray-300 mt-1">
              {status.unsupported_reason} Triage can still use saved reviews for a fully scored folder.
            </p>
          ) : status.repair_required ? (
            <p className="leading-relaxed text-gray-300 mt-1">
              {model.name} could not start. Repair may download libraries again. Your verified model
              files and saved reviews stay in place.
            </p>
          ) : !installed ? (
            <p className="leading-relaxed text-gray-300 mt-1">
              {settings && `${model.intro} `}
              {progress === 1
                ? 'Your model is on disk. Set up the supporting libraries to use it here.'
                : `One-time download of ${model.download}. Your photos stay on this device.`}
            </p>
          ) : settings ? (
            <p className="text-gray-400 mt-1 leading-relaxed">{model.details}</p>
          ) : null}
        </div>
        {downloading ? (
          <button
            type="button"
            className="control"
            disabled={pending || status?.stage === 'stopping'}
            onClick={() => update('cancel')}
          >
            Cancel {prefix}setup
          </button>
        ) : !status && error ? (
          <button type="button" className="control" onClick={() => update()}>
            Try again
          </button>
        ) : !installed && status && !status.unsupported_reason && !removing ? (
          <button
            type="button"
            className="control primary"
            disabled={pending}
            onClick={() => update('install')}
          >
            <Download size={15} />
            {status.repair_required ? `Repair ${model.name} setup` : label}
          </button>
        ) : null}
        {settings && status?.can_remove && !downloading && !confirm && (
          <button
            type="button"
            title={`Remove ${model.name}`}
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
            aria-label={prefix ? `${model.name} download` : 'Model download'}
            className="h-1.5 flex-1 accent-violet-300 rounded"
            value={status.downloaded}
            max={status.total}
          />
          <span className="tabular-nums text-gray-400 text-xs">
            {curator
              ? `${Math.round(status.downloaded / 1e6)} / ${Math.round(status.total / 1e6)} MB`
              : `${(status.downloaded / 1e9).toFixed(2)} / ${(status.total / 1e9).toFixed(2)} GB`}
          </span>
        </div>
      )}
      {removing && (
        <div className="mt-3 space-y-3">
          <p>{model.remove}</p>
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
              Remove {prefix}download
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
