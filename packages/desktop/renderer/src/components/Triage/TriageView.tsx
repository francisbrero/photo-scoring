import { useState, useEffect, useRef } from 'react';
import {
  Check,
  Copy,
  ExternalLink,
  FolderOpen,
  Heart,
  Images,
  LoaderCircle,
  X,
} from 'lucide-react';
import { LocalModel } from '../LocalModel';
import type { ModelSetup } from '../../hooks/useLocalAI';
import {
  startTriage,
  discoverPhotos,
  getTriageStatus,
  getTriageResults,
  cancelTriage,
  copySelectedPhotos,
  type TriageConfig,
  type TriageJob,
  type TriageStatus,
  type TriageResults,
} from '../../services/sidecar';

type LocalMode = 'quick' | 'local';
interface TriageViewProps {
  setup: ModelSetup;
  initialDirectory: string | null;
  initialCount: number;
  initialMode: LocalMode;
  onReviewed: (folder: string, mode: LocalMode, showScores: boolean) => void;
  favorites: ReadonlySet<string>;
  addFavorites: (ids: ReadonlySet<string>) => void;
  favoriteWarning: string;
  onClose: () => void;
}

const criteriaOptions = [
  { value: 'standout', label: 'Standout', description: 'Visual impact' },
  { value: 'quality', label: 'Technical quality', description: 'Focus and exposure' },
  { value: 'portfolio', label: 'Portfolio', description: 'Best overall' },
];

export function TriageView({
  setup,
  initialDirectory,
  initialCount,
  initialMode,
  onReviewed,
  favorites,
  addFavorites,
  favoriteWarning,
  onClose,
}: TriageViewProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [directory, setDirectory] = useState(initialDirectory);
  const [count, setCount] = useState(initialCount);
  const [mode, setMode] = useState<TriageConfig['mode']>(initialMode);
  const [target, setTarget] = useState('10%');
  const [criteria, setCriteria] = useState('standout');
  const [customCriteria, setCustomCriteria] = useState('');
  const [passes, setPasses] = useState<1 | 2>(2);
  const [job, setJob] = useState<TriageJob | null>(null);
  const [status, setStatus] = useState<TriageStatus | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [results, setResults] = useState<TriageResults | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());

  const onDevice = mode === 'quick' || mode === 'local';
  const keep =
    /^\d+(\.\d+)?%$/.test(target) && parseFloat(target) <= 100 && parseFloat(target) > 0
      ? Math.max(1, Math.floor((count * parseFloat(target)) / 100))
      : /^\d+$/.test(target)
        ? Math.min(Number(target), count)
        : 0;
  const processing = job && !results;
  const saved = selected.size > 0 && [...selected].every((id) => favorites.has(id));
  const smallList = results && results.final_selected <= 3;
  const custom = onDevice ? '' : customCriteria.trim();
  const criteriaLabel =
    custom || criteriaOptions.find((option) => option.value === criteria)?.label;

  useEffect(() => {
    const node = dialog.current!;
    node.showModal();
    return () => node.close();
  }, []);

  useEffect(() => {
    if (!job || results) return;
    let active = true;
    let failures = 0;
    let timer: ReturnType<typeof setTimeout>;
    async function poll(id: string) {
      try {
        const next = await getTriageStatus(id);
        if (!active) return;
        setStatus(next);
        if (next.status === 'completed') {
          const data = await getTriageResults(id);
          if (!active) return;
          setError('');
          setResults(data);
          setSelected(new Set(data.selected_photos.map((p) => p.image_id)));
        } else if (next.status === 'cancelled') {
          setJob(null);
          setStatus(null);
          setError('');
        } else if (next.status === 'failed') {
          setJob(null);
          setError(next.error_message || 'Triage failed.');
        } else {
          failures = 0;
          setError('');
          timer = setTimeout(() => poll(id), 900);
        }
      } catch {
        if (!active) return;
        if (++failures >= 3) {
          setJob(null);
          setError(
            'Lost contact with the scoring engine. Completed local reviews are saved. Try triage again.',
          );
          return;
        }
        setError('Waiting for the local scoring engine…');
        timer = setTimeout(() => poll(id), 2500);
      }
    }
    void poll(job.job_id);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [job, results]);

  async function run(action: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setError('');
    try {
      await action();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Triage unavailable.');
    } finally {
      setBusy(false);
    }
  }

  async function browse() {
    const folder = await window.electron.dialog.openDirectory();
    if (!folder) return;
    setDirectory(folder);
    setCount(0);
    const photos = await discoverPhotos(folder);
    const total = new Set(photos.map((p) => p.image_id)).size;
    if (!total || total > 2000) throw Error('Choose a folder with 1 to 2,000 distinct photos.');
    setCount(total);
  }

  async function start() {
    if (!directory) return;
    setStatus(null);
    const data = await startTriage({
      mode,
      directory,
      target,
      criteria: custom || criteria,
      passes,
    });
    setJob(data);
  }

  async function cancel() {
    if (!job) return;
    await cancelTriage(job.job_id);
    setJob(null);
    setStatus(null);
  }

  function close(showScores = false) {
    if (busy) return;
    if (processing) {
      void run(cancel);
      return;
    }
    if (
      results &&
      directory &&
      onDevice &&
      (showScores || (directory === initialDirectory && mode === initialMode))
    ) {
      onReviewed(directory, mode, showScores);
    }
    onClose();
  }

  function toggle(id: string) {
    setSelected((previous) => {
      const next = new Set(previous);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  async function copy() {
    if (!results) return;
    const dest = await window.electron.dialog.openDirectory(true);
    if (!dest) return;
    const response = await copySelectedPhotos(results.job_id, dest, [...selected]);
    alert(`Copied ${response.copied} photos to ${response.destination}`);
  }

  return (
    <dialog
      ref={dialog}
      aria-label="Photo Triage"
      onCancel={(event) => {
        event.preventDefault();
        close();
      }}
      className={`m-auto rounded-2xl max-h-[92vh] overflow-y-auto bg-gray-800 text-white border border-gray-700 backdrop:bg-black/70 text-sm ${!results ? 'w-[630px]' : smallList ? 'w-[780px]' : 'w-[1000px]'}`}
    >
      <div className="flex items-center justify-between p-5 border-b border-gray-700">
        <h2 className="flex gap-2 items-center text-lg font-semibold">
          <Images className="text-violet-300" size={20} />
          {results ? 'Triage Complete' : 'Photo Triage'}
        </h2>
        {!processing && (
          <button className="tool" title="Close triage" disabled={busy} onClick={() => close()}>
            <X size={20} />
          </button>
        )}
      </div>
      {error && (
        <p role="alert" className="px-6 pt-4 text-rose-300">
          {error}
        </p>
      )}
      {results ? (
        <>
          <div className="p-5">
            <p className="text-gray-300 mb-4 break-words">
              {criteriaLabel} · {results.final_selected} of {results.total_input} shortlisted
              {onDevice &&
                results.pass1_survivors < results.total_input &&
                ` · ${results.total_input - results.pass1_survivors} skipped`}
              {mode === 'local' && ' · Local AI'}
            </p>
            <div
              className={`grid gap-3 grid-cols-[repeat(auto-fit,minmax(178px,1fr))] ${results.final_selected === 1 ? 'max-w-[460px] mx-auto' : ''}`}
            >
              {results.selected_photos.map((photo) => (
                <div key={photo.image_id} className="group relative">
                  <button
                    className={`relative overflow-hidden w-full rounded-lg border-2 ${selected.has(photo.image_id) ? 'border-violet-300' : 'border-transparent hover:border-gray-400'}`}
                    aria-pressed={selected.has(photo.image_id)}
                    aria-label={photo.filename}
                    onClick={() => toggle(photo.image_id)}
                  >
                    {photo.thumbnail ? (
                      <img
                        src={`data:image/jpeg;base64,${photo.thumbnail}`}
                        alt=""
                        className="bg-gray-950 aspect-[4/3] w-full object-contain max-h-[44vh]"
                      />
                    ) : (
                      <div className="aspect-[4/3] bg-gray-950" />
                    )}
                    {selected.has(photo.image_id) && (
                      <Check
                        size={21}
                        className="p-1 bg-violet-300 rounded-full text-gray-950 absolute right-2 top-2"
                      />
                    )}
                    <div className="p-2 bg-gray-900 flex items-center justify-between gap-2">
                      <span className="truncate text-xs">{photo.filename}</span>
                      {photo.rating != null && (
                        <span className="text-violet-300 font-semibold tabular-nums">
                          {photo.rating.toFixed(1)}
                        </span>
                      )}
                    </div>
                  </button>
                  <button
                    className="absolute left-2 top-2 tool bg-gray-900/90 opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
                    title="Reveal in Finder"
                    onClick={() => window.electron.shell.showItemInFolder(photo.file_path)}
                  >
                    <ExternalLink size={15} />
                  </button>
                </div>
              ))}
            </div>
          </div>
          <div className="sticky bottom-0 flex flex-wrap gap-3 items-center border-t border-gray-700 p-5 bg-gray-800">
            {favoriteWarning && (
              <p role="alert" className="w-full text-amber-200">
                {favoriteWarning}
              </p>
            )}
            <span className="text-gray-300 mr-auto">
              {selected.size} of {results.selected_photos.length} selected
            </span>
            <button
              disabled={busy}
              className="control"
              onClick={() => {
                setJob(null);
                setResults(null);
                setError('');
              }}
            >
              New Triage
            </button>
            <button
              type="button"
              className="control"
              title="Add checked photos to your favorites"
              disabled={busy || !selected.size || saved}
              onClick={() => addFavorites(selected)}
            >
              <Heart size={16} fill={saved ? 'currentColor' : 'none'} />
              {saved ? 'In favorites' : 'Favorite picks'}
            </button>
            {onDevice && (
              <button disabled={busy} className="control" onClick={() => close(true)}>
                Review scores
              </button>
            )}
            <button
              disabled={busy || !selected.size}
              className="control primary"
              onClick={() => run(copy)}
            >
              <Copy size={16} />
              Copy to Folder
            </button>
          </div>
        </>
      ) : processing ? (
        <div className="p-7 space-y-4">
          <h3 role="status" className="flex gap-3 items-center font-medium text-base">
            <LoaderCircle size={18} className="text-violet-300 animate-spin" />
            {status?.progress?.message || 'Starting triage…'}
          </h3>
          <progress
            aria-label="Triage progress"
            className="w-full accent-violet-300"
            max={100}
            value={status?.progress?.percentage || 0}
          />
          <p className="text-gray-400">
            {mode === 'local'
              ? 'Qwen runs on this device. The first review loads the model. Completed reviews are saved.'
              : onDevice
                ? 'Checking local estimates and saved scores.'
                : 'Reviewing contact sheets.'}
          </p>
          <button disabled={busy} className="control" onClick={() => run(cancel)}>
            {mode === 'local' ? 'Stop after this photo' : 'Cancel'}
          </button>
        </div>
      ) : (
        <>
          <div className="space-y-5 px-6 py-5">
            <div className="flex items-center gap-3">
              <FolderOpen className="shrink-0 text-gray-400" size={18} />
              <div className="min-w-0 flex-1">
                <p className="truncate font-medium" title={directory || undefined}>
                  {directory?.split(/[\\/]/).pop() || 'Choose a folder'}
                </p>
                <p className="text-gray-400 text-xs mt-1">
                  {count
                    ? `${count.toLocaleString()} distinct ${count === 1 ? 'photo' : 'photos'}`
                    : 'Up to 2,000 photos. Identical files count once.'}
                </p>
              </div>
              <button disabled={busy} className="control" onClick={() => run(browse)}>
                Browse
              </button>
            </div>
            <label className="flex justify-between gap-3 items-center font-medium">
              Triage mode
              <select
                className="control"
                disabled={busy}
                value={mode}
                onChange={(event) => {
                  setError('');
                  setMode(event.target.value as TriageConfig['mode']);
                }}
              >
                <option value="quick">Local estimates</option>
                <option value="local">Local AI · Qwen</option>
                <option value="account">AI with account credits</option>
                <option value="openrouter">AI with OpenRouter key</option>
              </select>
            </label>
            {mode === 'local' && <LocalModel setup={setup} />}
            <fieldset>
              <legend className="font-medium mb-2">Keep</legend>
              <div className="grid grid-cols-5 gap-2">
                {['5%', '10%', '20%', '25%'].map((value) => (
                  <button
                    key={value}
                    className={`control ${value === target ? 'primary' : ''}`}
                    aria-pressed={value === target}
                    onClick={() => setTarget(value)}
                  >
                    Top {value}
                  </button>
                ))}
                <input
                  aria-label="Number or percentage to keep"
                  title="Enter a count or percentage"
                  className="preference text-center"
                  value={target}
                  onChange={(event) => setTarget(event.target.value.trim())}
                />
              </div>
            </fieldset>
            <fieldset>
              <legend className="font-medium mb-2">Choose by</legend>
              <div className="grid grid-cols-3 gap-2">
                {criteriaOptions.map((option) => (
                  <button
                    key={option.value}
                    onClick={() => {
                      setCriteria(option.value);
                      setCustomCriteria('');
                    }}
                    aria-pressed={!custom && criteria === option.value}
                    className={`text-left rounded-lg px-3 py-3 border ${!custom && criteria === option.value ? 'border-violet-300 bg-violet-300/10 text-violet-300' : 'border-gray-700 hover:bg-gray-700'}`}
                  >
                    <span className="block font-medium">{option.label}</span>
                    <span className="block text-xs text-gray-400 mt-1">{option.description}</span>
                  </button>
                ))}
              </div>
              {!onDevice && (
                <input
                  type="text"
                  aria-label="Custom selection criteria"
                  placeholder="Or describe what to keep, e.g. candid portraits in natural light"
                  value={customCriteria}
                  onChange={(event) => setCustomCriteria(event.target.value)}
                  className="preference mt-3 w-full"
                />
              )}
            </fieldset>
            {!onDevice && (
              <label className="flex items-center justify-between">
                Analysis depth
                <select
                  className="control"
                  value={passes}
                  onChange={(event) => setPasses(Number(event.target.value) as 1 | 2)}
                >
                  <option value="1">One pass · Thumbnail grids</option>
                  <option value="2">Two passes · Recheck shortlist</option>
                </select>
              </label>
            )}
            <p className="text-gray-400 leading-relaxed">
              {mode === 'quick'
                ? 'Ranks local pixel estimates. No uploads.'
                : mode === 'local'
                  ? criteria === 'quality'
                    ? 'Technical rankings are the same in both local modes. Choose Local estimates for speed, or keep Qwen to also save critiques.'
                    : 'Visual ratings weigh Qwen and local estimates equally. Technical ratings use pixel measurements. Reviews stay on this device.'
                  : mode === 'account'
                    ? 'Sends grids to the cloud for OpenRouter analysis. Each grid uses at least one account credit.'
                    : 'Sends grids to two vision models using your OpenRouter key. Provider charges apply.'}
            </p>
          </div>
          <div className="flex gap-4 justify-between items-center border-t border-gray-700 p-5">
            <span className="text-gray-300">
              {count > 2000
                ? 'Choose up to 2,000 distinct photos.'
                : !count
                  ? 'Choose a photo folder.'
                  : !keep
                    ? 'Enter a positive count or a percentage up to 100%.'
                    : `Keep ${keep} of ${count}`}
            </span>
            <button
              onClick={() => run(start)}
              disabled={
                !directory ||
                !count ||
                count > 2000 ||
                !keep ||
                busy ||
                (mode === 'local' && !setup.available)
              }
              className="control primary"
            >
              {busy ? 'Working…' : 'Start Triage'}
            </button>
          </div>
        </>
      )}
    </dialog>
  );
}
