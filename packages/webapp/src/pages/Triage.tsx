import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Check, CheckCircle2, Download, ImageOff, LoaderCircle, X } from 'lucide-react';
import { CloudPhotoPicker } from '../components/CloudPhotoPicker';
import { useAuth } from '../contexts/AuthContext';
import { useCloudFiles } from '../hooks/useCloudFiles';
import { triageRequest, useTriage } from '../hooks/useTriage';
import { PhotoImage } from '../studio/PhotoImage';
import { calculateTriageCredits, type TriageResults, type ProceedResponse } from '../types/triage';

const primary =
  'bg-violet-300 hover:bg-violet-200 text-gray-950 font-semibold rounded-lg px-5 py-3 disabled:opacity-50';
const secondary =
  'rounded-lg px-4 py-3 font-medium border border-[var(--border-color)] hover:border-violet-400 disabled:opacity-50';
const field =
  'mt-1.5 w-full p-3 rounded-lg bg-[var(--bg-secondary)] border border-[var(--border-color)]';
const creditLabel = (n: number) => n + (n === 1 ? ' credit' : ' credits');

function Shortlist({ results, close }: { results: TriageResults; close: () => void }) {
  const { session, credits, refreshCredits } = useAuth();
  const navigate = useNavigate();
  const photos = results.selected_photos;
  const [selected, setSelected] = useState(() => new Set(photos.map((photo) => photo.id)));
  const [done, setDone] = useState(new Set<string>());
  const [progress, setProgress] = useState('');
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState('');
  const stop = useRef(false);
  useEffect(
    () => () => {
      stop.current = true;
    },
    [],
  );

  function toggle(id: string) {
    const next = new Set(selected);
    if (!next.delete(id)) next.add(id);
    setSelected(next);
  }
  async function score() {
    if (!session || progress || !selected.size) return;
    const ids = [...selected];
    stop.current = false;
    setError('');
    try {
      for (const [index, id] of ids.entries()) {
        if (stop.current) return;
        setProgress('Scoring ' + (index + 1) + ' of ' + ids.length);
        const response = await triageRequest(session.access_token, results.job_id + '/proceed', {
          method: 'POST',
          body: JSON.stringify({ photo_ids: [id] }),
        });
        const result: ProceedResponse = await response.json();
        if (result.scored_count !== 1) throw Error('The review did not finish. Please retry.');
        setDone((current) => new Set(current).add(id));
        setSelected((current) => {
          const remaining = new Set(current);
          remaining.delete(id);
          return remaining;
        });
      }
      if (!stop.current) navigate('/dashboard');
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Scoring stopped. Please retry.');
    } finally {
      setProgress('');
      void refreshCredits();
    }
  }

  async function download() {
    if (!session) return;
    setDownloading(true);
    setError('');
    try {
      const response = await triageRequest(session.access_token, results.job_id + '/download');
      const url = URL.createObjectURL(await response.blob());
      const a = document.createElement('a');
      a.href = url;
      a.download = 'shortlist-' + results.job_id.slice(0, 8) + '.zip';
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 10000);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not download the shortlist.');
    } finally {
      setDownloading(false);
    }
  }

  const busy = Boolean(progress) || downloading;
  return (
    <div className="max-w-5xl mx-auto">
      <div className="flex items-center justify-between gap-4 mb-2">
        <h1 className="text-3xl font-semibold">Your shortlist</h1>
        <button className="underline text-sm disabled:opacity-50" onClick={close} disabled={busy}>
          New triage
        </button>
      </div>
      <p className="mb-6 text-[var(--text-secondary)]">
        AI picked {photos.length} of {results.total_input} photos. Choose the ones to save and score
        in your cloud library.
      </p>
      <div className="flex flex-wrap justify-between items-center gap-3 mb-4">
        <div className="flex items-center gap-4 text-sm">
          <span>{selected.size} selected</span>
          <button
            className="underline disabled:opacity-50"
            disabled={busy || done.size === photos.length}
            onClick={() => {
              setSelected(
                selected.size
                  ? new Set()
                  : new Set(photos.map((p) => p.id).filter((id) => !done.has(id))),
              );
            }}
          >
            {selected.size ? 'Clear selection' : 'Select all'}
          </button>
        </div>
        <button
          onClick={download}
          disabled={busy}
          className="flex items-center gap-2 text-sm disabled:opacity-50"
        >
          <Download size={16} aria-hidden />{' '}
          {downloading ? 'Preparing ZIP…' : 'Download full shortlist'}
        </button>
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3 mb-6">
        {photos.map((photo) => {
          const picked = selected.has(photo.id);
          const saved = done.has(photo.id);
          return (
            <button
              type="button"
              key={photo.id}
              disabled={busy || saved}
              aria-pressed={picked}
              onClick={() => toggle(photo.id)}
              className={
                'min-w-0 overflow-hidden rounded-xl border-2 text-left bg-[var(--bg-secondary)] ' +
                (picked ? 'border-[var(--cloud-accent)]' : 'border-transparent')
              }
            >
              <div className="relative aspect-[4/3] bg-[var(--bg-tertiary)] grid place-items-center">
                {photo.thumbnail_url ? (
                  <img
                    src={photo.thumbnail_url}
                    alt=""
                    loading="lazy"
                    className={
                      'w-full h-full absolute object-cover ' + (picked || saved ? '' : 'opacity-55')
                    }
                  />
                ) : (
                  <ImageOff className="opacity-60" aria-hidden />
                )}
                <span
                  className={
                    'absolute top-2 right-2 w-6 h-6 rounded-full grid place-items-center ' +
                    (picked
                      ? 'bg-violet-300 text-gray-950'
                      : saved
                        ? 'bg-emerald-300 text-gray-950'
                        : 'border border-white bg-black/30')
                  }
                >
                  {saved ? (
                    <CheckCircle2 size={17} aria-hidden />
                  ) : (
                    picked && <Check size={17} aria-hidden />
                  )}
                </span>
              </div>
              <p className="px-3 py-2 text-sm truncate">
                {saved && 'Saved · '}
                {photo.original_filename}
              </p>
            </button>
          );
        })}
      </div>
      <div className="sticky bottom-0 bg-[var(--bg-primary)] border-t border-[var(--border-color)] py-4">
        {error && (
          <p role="alert" className="text-rose-400 mb-3">
            {error}
          </p>
        )}
        <div className="flex flex-wrap items-center gap-4">
          <button
            className={primary}
            disabled={busy || !selected.size}
            aria-live="polite"
            onClick={score}
          >
            {progress || 'Score selected'}
          </button>
          {progress && (
            <button
              className="underline text-sm"
              onClick={() => {
                stop.current = true;
              }}
            >
              Stop after this photo
            </button>
          )}
          {done.size > 0 && (
            <Link className="underline text-sm" to="/dashboard">
              {done.size} in library
            </Link>
          )}
          {!progress && (
            <p className="text-sm text-[var(--text-secondary)]">
              Up to {creditLabel(selected.size)}
              {credits !== null && ' · ' + credits + ' available'}. Cached reviews are free.
            </p>
          )}
        </div>
      </div>
    </div>
  );
}

export default function Triage() {
  const { credits } = useAuth();
  const { uploaded, open, jobId, start, cancel, recent, results, status, error } = useTriage();
  const selection = useCloudFiles(2000);
  const { files, setFiles, preparing, clear } = selection;
  const [target, setTarget] = useState('25%');
  const [criteria, setCriteria] = useState('standout');
  const [passes, setPasses] = useState<1 | 2>(2);
  const cost = calculateTriageCredits(files.length);

  if (results)
    return (
      <Shortlist
        results={results}
        close={() => {
          clear();
          open('');
        }}
      />
    );

  if (uploaded !== null || jobId) {
    const pct = uploaded !== null ? (100 * uploaded) / files.length : status?.progress?.percentage;
    const phase =
      uploaded !== null
        ? uploaded < files.length
          ? 'Uploading ' + uploaded + ' of ' + files.length
          : 'Starting triage…'
        : status?.progress?.message || 'Opening shortlist…';
    return (
      <div className="max-w-lg mx-auto text-center py-16">
        <LoaderCircle
          aria-hidden
          size={40}
          className="mx-auto animate-spin text-[var(--cloud-accent)] mb-6"
        />
        <h1 role="status" className="text-2xl font-semibold mb-4">
          {phase}
        </h1>
        <progress
          value={pct}
          max={100}
          aria-label="Triage progress"
          className="w-full accent-violet-400 h-2"
        />
        {error && (
          <p role="alert" className="text-rose-400 mt-4">
            {error}
          </p>
        )}
        {uploaded === null && (
          <div className="mt-8 flex justify-center gap-5">
            <button className={secondary} onClick={() => open('')}>
              Finish in background
            </button>
            <button className="text-sm underline" onClick={cancel}>
              Cancel triage
            </button>
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="max-w-4xl mx-auto">
      <h1 className="text-3xl font-semibold mb-3">Triage</h1>
      <p className="text-[var(--text-secondary)] mb-6">
        Compare up to 2,000 photos on AI-reviewed contact sheets. Originals go to temporary cloud
        storage. You have 24 hours to download the shortlist or score individual picks.
      </p>
      <CloudPhotoPicker selection={selection} />
      {error && (
        <p className="mt-4 text-rose-400" role="alert">
          {error}
        </p>
      )}
      {files.length > 0 && (
        <>
          <div className="my-5 flex items-center justify-between gap-3">
            <h2 className="text-lg font-medium">
              {files.length} {files.length === 1 ? 'photo' : 'photos'}
            </h2>
            <button onClick={clear} disabled={Boolean(preparing)} className="text-sm underline">
              Clear selection
            </button>
          </div>
          <div className="grid grid-cols-3 sm:grid-cols-5 lg:grid-cols-7 gap-2 max-h-80 overflow-y-auto">
            {files.map(({ id, file, thumb }) => (
              <div key={id} className="relative min-w-0">
                <PhotoImage
                  src={thumb}
                  loading="lazy"
                  alt=""
                  className="w-full aspect-[4/3] rounded-lg object-cover"
                />
                <p className="text-xs my-1 truncate text-[var(--text-secondary)]">{file.name}</p>
                <button
                  aria-label={'Remove ' + file.name}
                  className="absolute right-1 top-1 bg-black/70 p-1 rounded-full text-white"
                  disabled={Boolean(preparing)}
                  onClick={() => setFiles((current) => current.filter((photo) => photo.id !== id))}
                >
                  <X size={15} />
                </button>
              </div>
            ))}
          </div>
          <div className="grid sm:grid-cols-3 gap-4 my-6 text-sm">
            <label>
              Keep
              <select
                value={target}
                onChange={(event) => setTarget(event.target.value)}
                className={field}
              >
                {['10%', '25%', '50%'].map((value) => (
                  <option key={value} value={value}>
                    Top {value}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Prioritize
              <select
                value={criteria}
                onChange={(event) => setCriteria(event.target.value)}
                className={field}
              >
                <option value="standout">Visual impact</option>
                <option value="quality">Technical quality</option>
              </select>
            </label>
            <label>
              Review
              <select
                value={passes}
                onChange={(event) => setPasses(event.target.value === '1' ? 1 : 2)}
                className={field}
              >
                <option value="1">One pass</option>
                <option value="2">Two passes</option>
              </select>
            </label>
          </div>
          <div className="flex flex-wrap gap-4 items-center">
            <button
              className={primary}
              disabled={Boolean(preparing) || (credits !== null && credits < cost)}
              onClick={() =>
                start(
                  files.map(({ file }) => file),
                  { target, criteria, passes },
                )
              }
            >
              Start triage · {creditLabel(cost)}
            </button>
            {credits !== null && (
              <p className="text-sm text-[var(--text-secondary)]">
                {creditLabel(credits)} available{' '}
                {credits < cost && (
                  <Link className="underline" to="/pricing">
                    Get credits
                  </Link>
                )}
              </p>
            )}
          </div>
        </>
      )}
      {recent.length > 0 && (
        <section className="mt-10">
          <h2 className="text-xl font-semibold mb-4">Recent jobs</h2>
          {recent.map((item) => (
            <div
              key={item.job_id}
              className="flex items-center justify-between gap-3 border-t border-[var(--border-color)] py-4"
            >
              <div>
                <p>
                  {item.total_input} photos ·{' '}
                  {item.status === 'completed'
                    ? 'Ready'
                    : Math.round(item.progress_percentage) + '%'}
                </p>
                <p className="text-[var(--text-secondary)] text-sm">
                  {new Date(item.created_at).toLocaleString()}
                </p>
              </div>
              <button
                className={secondary}
                disabled={Boolean(preparing)}
                onClick={() => open(item.job_id)}
              >
                {item.status === 'completed' ? 'View shortlist' : 'Resume'}
              </button>
            </div>
          ))}
        </section>
      )}
    </div>
  );
}
