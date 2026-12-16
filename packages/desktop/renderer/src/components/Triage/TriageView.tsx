import { useState, useEffect, useRef } from 'react';
import { Copy, FolderOpen, Heart, Images, LoaderCircle, X } from 'lucide-react';
import { LocalModel } from '../LocalModel';
import { BlindReview } from './BlindReview';
import { Shortlist } from './Shortlist';
import { saveForReload, type ResumedTriage } from './session';
import type { ModelSetup } from '../../hooks/useLocalAI';
import {
  startTriage,
  discoverPhotos,
  getTriageStatus,
  getTriageResults,
  TriageConflict,
  cancelTriage,
  copyFavorites,
  copyKeepers,
  getBlindCollection,
  sealChoices,
  type BlindCollection,
  type TriageConfig,
  type TriageJob,
  type TriageStatus,
  type TriageResults,
} from '../../services/sidecar';

type LocalMode = 'quick' | 'local';
type Comparison =
  { kind: 'blind'; count: number; collectionId: string } | { kind: 'folder'; path: string };
interface TriageViewProps {
  resumed: ResumedTriage | null;
  startTest: boolean;
  appleVision: boolean;
  setup: ModelSetup;
  curator: ModelSetup;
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
  resumed,
  startTest,
  appleVision,
  setup,
  curator,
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
  const previous = resumed?.job.config;
  const previousCriteria = previous?.criteria ?? 'standout';
  const [directory, setDirectory] = useState(previous?.directory ?? initialDirectory);
  const [count, setCount] = useState(resumed?.job.photo_count ?? initialCount);
  const [mode, setMode] = useState<TriageConfig['mode']>(
    previous?.mode ?? (appleVision && initialMode === 'quick' ? 'apple' : initialMode),
  );
  const [chosenTarget, setTarget] = useState<string | null>(previous?.target ?? null);
  const standard = criteriaOptions.some(({ value }) => value === previousCriteria);
  const [criteria, setCriteria] = useState(standard ? previousCriteria : 'standout');
  const [groupSimilar, setGroupSimilar] = useState(previous?.group_similar ?? false);
  const [includeBuiltins, setIncludeBuiltins] = useState(previous?.include_builtins ?? true);
  const [includeCurator, setIncludeCurator] = useState(previous?.include_curator ?? false);
  const [includeQwen, setIncludeQwen] = useState(previous?.include_qwen ?? false);
  const [testOpen, setTesting] = useState(
    startTest || !!(previous?.check_blind || previous?.keeper_folder),
  );
  const [comparison, setComparison] = useState<Comparison | null>(() => {
    if (previous?.keeper_folder) return { kind: 'folder', path: previous.keeper_folder };
    if (previous?.check_blind && resumed) {
      return {
        kind: 'blind',
        count: resumed.job.keeper_count,
        collectionId: resumed.job.collection_id,
      };
    }
    return null;
  });
  const [blind, setBlind] = useState<BlindCollection | null>(null);
  const [customCriteria, setCustomCriteria] = useState(
    standard || previousCriteria === 'keepers' ? '' : previousCriteria,
  );
  const [passes, setPasses] = useState<1 | 2>(previous?.passes ?? 2);
  const [job, setJob] = useState<TriageJob | null>(resumed?.job ?? null);
  const draft = resumed?.draft?.jobId === job?.job_id ? resumed?.draft : undefined;
  const [status, setStatus] = useState<TriageStatus | null>(null);
  const ending = useRef<'results' | 'cancel' | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [results, setResults] = useState<TriageResults | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());

  const hasScores = mode === 'quick' || mode === 'local';
  const keeperMode = mode === 'curator' || mode === 'apple' || mode === 'apple-curator';
  const onDevice = hasScores || keeperMode;
  const extraMethods = [
    mode !== 'quick' && 'Quick estimates',
    appleVision && mode !== 'apple' && mode !== 'apple-curator' && 'Apple Vision',
  ]
    .filter(Boolean)
    .join(' and ');
  const testing = testOpen || comparison !== null;
  const needsReference = testing && !comparison;
  const offerCurator = curator.available && mode !== 'curator' && mode !== 'apple-curator';
  const offerQwen = setup.available && mode !== 'local';
  const model =
    mode === 'curator' || mode === 'apple-curator' ? curator : mode === 'local' ? setup : null;
  const target = chosenTarget ?? (onDevice ? '30%' : '10%');
  const keep =
    /^\d+(\.\d+)?%$/.test(target) && parseFloat(target) <= 100 && parseFloat(target) > 0
      ? Math.max(1, Math.floor((count * parseFloat(target)) / 100))
      : /^\d+$/.test(target)
        ? Math.min(Number(target), count)
        : 0;
  const processing = job && !results;
  const receiving = status?.status === 'completed';
  const saved = selected.size > 0 && [...selected].every((id) => favorites.has(id));
  const smallList = results && results.final_selected <= 3;
  const added = results
    ? selected.size - results.selected_photos.filter((photo) => selected.has(photo.image_id)).length
    : 0;
  const custom = onDevice ? '' : customCriteria.trim();
  const rankers = {
    apple: 'Apple Vision',
    'apple-curator': 'Apple Vision + Curator',
    curator: 'Local AI · Curator',
  };
  const criteriaLabel = keeperMode
    ? rankers[mode]
    : custom || criteriaOptions.find((option) => option.value === criteria)?.label;
  const modeHelp = {
    quick: 'Estimates use image detail, color and exposure. No uploads.',
    apple:
      'Uses the visual appeal model built into macOS. No download, account or upload. Your library scores stay unchanged.',
    'apple-curator':
      'Ranks photos offline using 75% Apple Vision and 25% Curator. Scores show relative position in this folder.',
    curator:
      'Curator ranks photos for a shortlist on your CPU. It works independently of Qwen and leaves library scores unchanged.',
    local:
      criteria === 'quality'
        ? 'Technical rankings are the same with Qwen and Local estimates. Choose Local estimates for speed, or keep Qwen to also save critiques.'
        : 'Visual ratings weigh Qwen and local estimates equally. Technical ratings use pixel measurements. Reviews stay on this device.',
    account:
      'Sends grids to the cloud for OpenRouter analysis. Each grid uses at least one account credit.',
    openrouter:
      'Sends grids to two vision models using your OpenRouter key. Provider charges apply.',
  };

  useEffect(() => {
    const node = dialog.current!;
    node.showModal();
    return () => node.close();
  }, []);

  useEffect(() => {
    if (!job || results) return;
    let active = true;
    // The engine may finish sending results between pagehide and the next
    // renderer's first request. Reconnect by ID even if it marked them read.
    const save = () => saveForReload(draft ?? { jobId: job.job_id });
    window.addEventListener('pagehide', save);
    let failures = 0;
    let timer: ReturnType<typeof setTimeout>;
    const stopped = () => !active || ending.current === 'cancel';
    async function poll(id: string) {
      if (stopped()) return;
      try {
        const next = await getTriageStatus(id);
        if (stopped()) return;
        setStatus(next);
        if (next.status === 'completed') {
          // Claim the job before the next render disables Cancel. The engine
          // records a first look when it returns this shortlist.
          ending.current = 'results';
          const data = await getTriageResults(id);
          if (stopped()) return;
          setError('');
          setResults(data);
          setSelected(new Set(draft?.checked ?? data.selected_photos.map((p) => p.image_id)));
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
      } catch (reason) {
        if (stopped()) return;
        if (reason instanceof TriageConflict) {
          setJob(null);
          setError(reason.message);
          return;
        }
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
      window.removeEventListener('pagehide', save);
      active = false;
      clearTimeout(timer);
    };
  }, [job, results, draft]);

  async function run(action: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setError('');
    setNotice('');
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
    setComparison(null);
    setIncludeCurator(false);
    setIncludeQwen(false);
    setCount(0);
    const photos = await discoverPhotos(folder);
    const total = new Set(photos.map((p) => p.image_id)).size;
    if (!total || total > 2000) throw Error('Choose a folder with 1 to 2,000 distinct photos.');
    setCount(total);
  }

  async function beginReview() {
    if (!directory) return;
    const collection = await getBlindCollection(directory);
    setCount(collection.photos.length);
    if (collection.saved_count !== null) {
      setComparison({
        kind: 'blind',
        count: collection.saved_count,
        collectionId: collection.collection_id,
      });
    } else {
      setBlind(collection);
    }
  }

  async function useFolder() {
    const folder = await window.electron.dialog.openDirectory();
    if (folder) setComparison({ kind: 'folder', path: folder });
  }

  async function start() {
    if (!directory || needsReference || (testing && !onDevice)) return;
    ending.current = null;
    setStatus(null);
    const data = await startTriage({
      mode,
      directory,
      target,
      criteria: keeperMode ? 'keepers' : custom || criteria,
      passes,
      group_similar: onDevice && groupSimilar,
      include_builtins: onDevice && !!comparison && !!extraMethods && includeBuiltins,
      include_curator: onDevice && !!comparison && offerCurator && includeCurator,
      include_qwen: onDevice && !!comparison && offerQwen && includeQwen,
      check_blind: onDevice && comparison?.kind === 'blind',
      blind_collection_id:
        onDevice && comparison?.kind === 'blind' ? comparison.collectionId : undefined,
      keeper_folder: onDevice && comparison?.kind === 'folder' ? comparison.path : undefined,
    });
    setJob(data);
  }

  async function cancel() {
    if (!job || ending.current) return;
    ending.current = 'cancel';
    try {
      await cancelTriage(job.job_id);
    } catch (error) {
      // Restart polling if the stop failed while a status request was pending.
      ending.current = null;
      setJob({ ...job });
      throw error;
    }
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
      hasScores &&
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
    if (!directory || !results) return;
    const dest = await window.electron.dialog.openDirectory(true);
    if (!dest) return;
    const photos = [
      ...results.selected_photos,
      ...results.remaining_photos,
      ...results.unscored_photos,
    ].filter((item) => selected.has(item.image_id));
    if (photos.length !== selected.size) throw new Error('Review your selection before copying.');
    const copied = await copyFavorites(
      directory,
      dest,
      photos,
      comparison?.kind === 'folder' ? comparison.path : undefined,
    );
    alert(`Copied ${copied} photos to ${dest}`);
  }

  async function copyBlindChoices() {
    if (!directory || comparison?.kind !== 'blind') return;
    const destination = await window.electron.dialog.openDirectory(true);
    if (!destination) return;
    const n = await copyKeepers(directory, comparison.collectionId, destination);
    setNotice(`Copied ${n} ${n === 1 ? 'keeper' : 'keepers'} to ${destination}`);
  }

  const keeperCopy = comparison?.kind === 'blind' && (
    <button
      type="button"
      title="Copy every original you kept in the blind review to a separate folder"
      className="shrink-0 inline-flex items-center gap-1 text-violet-300 hover:underline"
      disabled={busy}
      onClick={() => run(copyBlindChoices)}
    >
      <Copy size={14} /> Copy my keepers
    </button>
  );

  return (
    <dialog
      ref={dialog}
      aria-label="Photo Triage"
      onCancel={(event) => {
        event.preventDefault();
        if (!blind) close();
      }}
      className={`m-auto rounded-2xl max-h-[92vh] overflow-y-auto bg-gray-800 text-white border border-gray-700 backdrop:bg-black/70 text-sm ${blind ? 'w-[940px]' : !results ? 'w-[650px]' : smallList ? 'w-[780px]' : 'w-[1000px]'}`}
    >
      {blind && directory ? (
        <BlindReview
          photos={blind.photos}
          collectionId={blind.collection_id}
          previouslyRanked={blind.previously_ranked}
          onBack={() => setBlind(null)}
          onFinish={async (keepers, passes) => {
            await sealChoices(directory, blind.collection_id, keepers, passes);
            setComparison({
              kind: 'blind',
              count: keepers.length,
              collectionId: blind.collection_id,
            });
            setBlind(null);
          }}
        />
      ) : (
        <>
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
          {notice && (
            <p role="status" className="px-6 pt-4 break-words text-emerald-300">
              {notice}
            </p>
          )}
          {results ? (
            <>
              <div className="p-5">
                <p className="text-gray-300 mb-4 break-words">
                  {mode === 'quick' && 'Quick · '}
                  {mode === 'local' && 'Qwen · '}
                  {criteriaLabel} · {results.final_selected} of {results.total_input} shortlisted
                  {onDevice && groupSimilar && ' · One per burst first'}
                </p>
                <Shortlist
                  draft={draft}
                  results={results}
                  selected={selected}
                  toggle={toggle}
                  keeperCopy={keeperCopy}
                  groupSimilar={groupSimilar}
                />
              </div>
              <div className="sticky bottom-0 flex flex-wrap gap-3 items-center border-t border-gray-700 p-5 bg-gray-800">
                {favoriteWarning && (
                  <p role="alert" className="w-full text-amber-200">
                    {favoriteWarning}
                  </p>
                )}
                <span className="text-gray-300 mr-auto">
                  {added
                    ? `${selected.size} selected · ${added} extra`
                    : `${selected.size} of ${results.selected_photos.length} selected`}
                </span>
                <button
                  disabled={busy}
                  className="control"
                  onClick={() => {
                    setJob(null);
                    setResults(null);
                    setError('');
                    setNotice('');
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
                {hasScores && results.pass1_survivors > 0 && (
                  <button
                    disabled={busy}
                    className="control"
                    title="Leave the shortlist and open all photos outside the review budget"
                    onClick={() => close(true)}
                  >
                    {results.keeper_report ? 'Open all photos' : 'Review scores'}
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
                {receiving
                  ? 'Preparing shortlist…'
                  : status?.progress?.message || 'Starting triage…'}
              </h3>
              <progress
                aria-label="Triage progress"
                className="w-full accent-violet-300"
                max={100}
                value={receiving ? 100 : status?.progress?.percentage || 0}
              />
              <p className="text-gray-400">
                {mode === 'local'
                  ? 'Qwen runs on this device. The first review loads the model. Completed reviews are saved.'
                  : keeperMode
                    ? `${rankers[mode]} ranks your photos offline and saves completed reviews.`
                    : mode === 'quick'
                      ? 'Checking local estimates and saved scores.'
                      : 'Reviewing contact sheets.'}
              </p>
              <button disabled={busy || receiving} className="control" onClick={() => run(cancel)}>
                {mode === 'local' ? 'Stop after this photo' : 'Cancel'}
              </button>
            </div>
          ) : (
            <>
              <fieldset disabled={busy} className="min-w-0 space-y-5 px-6 py-5">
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
                    <optgroup label="Offline shortlist">
                      {appleVision && <option value="apple">{rankers.apple} · Built in</option>}
                      {appleVision && (
                        <option value="apple-curator">{rankers['apple-curator']}</option>
                      )}
                      <option value="curator">{rankers.curator}</option>
                    </optgroup>
                    <optgroup label="Offline library scores">
                      <option value="quick">Local estimates</option>
                      <option value="local">Local AI · Qwen</option>
                    </optgroup>
                    <optgroup label="Paid cloud review" disabled={testing}>
                      <option value="account">AI with account credits</option>
                      <option value="openrouter">AI with OpenRouter key</option>
                    </optgroup>
                  </select>
                </label>
                {model && <LocalModel key={mode} setup={model} />}
                <fieldset>
                  <legend className="font-medium mb-2">Keep</legend>
                  <div className="grid grid-cols-5 gap-2">
                    {['5%', '10%', '20%', '30%'].map((value) => (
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
                {!keeperMode && (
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
                          <span className="block text-xs text-gray-400 mt-1">
                            {option.description}
                          </span>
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
                )}
                {onDevice && (
                  <div className="space-y-3">
                    <label className="flex items-center gap-2 cursor-pointer">
                      <input
                        type="checkbox"
                        className="accent-violet-300"
                        checked={groupSimilar}
                        onChange={(e) => setGroupSimilar(e.target.checked)}
                      />
                      Show one per burst first
                      <span className="text-xs text-gray-400">
                        Compare similar frames after triage
                      </span>
                    </label>
                    {comparison && extraMethods && (
                      <label className="flex items-center gap-2 cursor-pointer">
                        <input
                          type="checkbox"
                          className="accent-violet-300"
                          checked={includeBuiltins}
                          onChange={(e) => setIncludeBuiltins(e.target.checked)}
                        />
                        <span>
                          Compare with {extraMethods}
                          <span className="block text-xs text-gray-400">
                            Adds time on the first run. No downloads or extra photos to review.
                          </span>
                        </span>
                      </label>
                    )}
                    {comparison && (offerCurator || offerQwen) && (
                      <div className="flex flex-wrap gap-x-5 gap-y-1">
                        {offerCurator && (
                          <label className="flex items-center gap-2 cursor-pointer">
                            <input
                              type="checkbox"
                              className="accent-violet-300"
                              checked={includeCurator}
                              onChange={(e) => setIncludeCurator(e.target.checked)}
                            />
                            Compare with Curator
                          </label>
                        )}
                        {offerQwen && (
                          <label className="flex items-center gap-2 cursor-pointer">
                            <input
                              type="checkbox"
                              className="accent-violet-300"
                              checked={includeQwen}
                              onChange={(e) => setIncludeQwen(e.target.checked)}
                            />
                            Compare with Qwen
                          </label>
                        )}
                        <p className="w-full text-xs text-gray-400">
                          Uses installed models for missing reviews only.
                          {offerQwen && ' Qwen can take minutes or hours.'}
                        </p>
                      </div>
                    )}
                    {comparison ? (
                      <div className="flex items-center gap-3 rounded-lg bg-violet-300/10 px-3 py-2">
                        <span className="mr-auto text-violet-200 truncate">
                          {comparison.kind === 'blind'
                            ? `Testing against ${comparison.count} sealed ${comparison.count === 1 ? 'keeper' : 'keepers'}`
                            : `Testing against ${comparison.path.split(/[\\/]/).pop()}`}
                        </span>
                        {keeperCopy}
                        <button
                          className="tool"
                          title="Remove comparison"
                          onClick={() => {
                            setComparison(null);
                            setIncludeCurator(false);
                            setIncludeQwen(false);
                            setNotice('');
                            setTesting(false);
                          }}
                        >
                          <X size={16} />
                        </button>
                      </div>
                    ) : (
                      <details
                        open={testing}
                        onToggle={(event) => setTesting(event.currentTarget.open)}
                        className="text-sm rounded-lg border border-gray-700 p-3"
                      >
                        <summary className="cursor-pointer font-medium">
                          Test against my picks
                        </summary>
                        <p className="text-gray-400 mt-2 leading-5">
                          Can a 30% shortlist find 90% of your keepers? Choose a separate folder of
                          original copies or mark every photo before seeing suggestions. Tests run
                          offline. Your choices stay on this device.
                        </p>
                        <div className="flex gap-2 mt-3">
                          <button
                            className="control"
                            disabled={!count || busy}
                            onClick={() => run(beginReview)}
                          >
                            Blind review
                          </button>
                          <button
                            className="control"
                            disabled={!count || busy}
                            onClick={() => run(useFolder)}
                          >
                            Choose keeper folder
                          </button>
                          <button
                            className="text-violet-300 hover:underline px-2"
                            onClick={() => setTesting(false)}
                          >
                            Skip test
                          </button>
                        </div>
                      </details>
                    )}
                  </div>
                )}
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
                  {modeHelp[mode]}
                  {mode === 'quick' && (
                    <>
                      {' '}
                      <button
                        className="text-violet-300 hover:underline"
                        onClick={() => {
                          setError('');
                          setMode('curator');
                        }}
                      >
                        Try Curator
                      </button>{' '}
                      for an offline AI shortlist.
                    </>
                  )}
                </p>
              </fieldset>
              <div className="sticky bottom-0 flex gap-4 justify-between items-center border-t border-gray-700 p-5 bg-gray-800">
                <span className="text-gray-300">
                  {count > 2000
                    ? 'Choose up to 2,000 distinct photos.'
                    : !count
                      ? 'Choose a photo folder.'
                      : needsReference
                        ? 'Add your picks before ranking.'
                        : !keep
                          ? 'Enter a positive count or a percentage up to 100%.'
                          : `Review ${keep} of ${count}`}
                </span>
                <div className="flex items-center gap-2">
                  {model?.status?.state === 'missing' && directory && keep > 0 && count <= 2000 && (
                    <button
                      className="control"
                      disabled={busy || model.pending || needsReference}
                      title="Use existing reviews if every photo has been ranked before"
                      onClick={() => run(start)}
                    >
                      Use saved reviews
                    </button>
                  )}
                  <button
                    onClick={() => run(start)}
                    disabled={
                      !directory ||
                      !count ||
                      count > 2000 ||
                      !keep ||
                      needsReference ||
                      busy ||
                      (model !== null && !model.available)
                    }
                    className="control primary"
                  >
                    {busy ? 'Working…' : 'Start Triage'}
                  </button>
                </div>
              </div>
            </>
          )}
        </>
      )}
    </dialog>
  );
}
