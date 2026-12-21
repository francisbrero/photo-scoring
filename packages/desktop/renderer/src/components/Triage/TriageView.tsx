import { useState, useEffect, useRef } from 'react';
import { Copy, FolderOpen, Heart, Images, ListChecks, LoaderCircle, X } from 'lucide-react';
import { LocalModel } from '../LocalModel';
import { libraryModels } from '../../libraryScores';
import { BlindReview } from './BlindReview';
import { ReferenceOptions } from './ReferenceOptions';
import { SelectionReport } from './SelectionReport';
import { Shortlist } from './Shortlist';
import type { ResumedTriage } from './session';
import { budgetWarning, folderLabel, targetSize } from './target';
import { useFolderLayout } from './useFolderLayout';
import { useTriageJob } from './useTriageJob';
import type { LocalModels, ModelSetup } from '../../hooks/useLocalAI';
import {
  discoverPhotos,
  checkKeeperFolder,
  copyPhotos,
  copyKeepers,
  getBlindCollection,
  sealChoices,
  skipComparisons,
  type BlindCollection,
  type LibraryScores,
  type MatchedFolder,
  type TravelTest,
  type TriageConfig,
} from '../../services/sidecar';

type LocalMode = 'quick' | 'local';
type TravelSource = Pick<TravelTest, 'trips' | 'layout_id' | 'other_edits_id'>;

type Comparison =
  | { kind: 'blind'; count: number; collectionId: string }
  | {
      kind: 'folder';
      count: number;
      path: string;
      folderId: string;
      travel?: TravelSource;
    };
interface TriageViewProps {
  requireSaved: boolean;
  resumed: ResumedTriage | null;
  startTest: boolean;
  appleVision: boolean;
  models: LocalModels;
  initialDirectory: string | null;
  initialCount: number;
  initialMode: LocalMode;
  library?: LibraryScores;
  partiallyScored: boolean;
  onStarted: (config: TriageConfig) => void;
  onReviewScores: (folder: string, mode: LocalMode) => void;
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

const percentagePresets = ['5%', '10%', '20%', '30%'];

const rankers = {
  apple: 'Apple Vision',
  'apple-highlights': 'Travel highlights',
  'apple-editor': 'Travel editor',
  'apple-siglip': 'Travel editor · SigLIP',
  'apple-siglip-qwen': 'Travel editor · SigLIP + Qwen',
  'apple-scenes': 'Travel editor · Scene coverage',
  'apple-five': 'Travel editor · Five together',
  'apple-curator': 'Apple Vision + Curator',
  curator: 'Local AI · Curator',
};

function isKeeperMode(mode: TriageConfig['mode']): mode is keyof typeof rankers {
  return Object.hasOwn(rankers, mode);
}

// Keep setup reachable after a failed status check so the user can retry.
function showSetup({ status, error }: ModelSetup) {
  return status ? !status.unsupported_reason : !!error;
}

export function TriageView({
  requireSaved,
  resumed,
  startTest,
  appleVision,
  models,
  initialDirectory,
  initialCount,
  initialMode,
  library,
  partiallyScored,
  onStarted,
  onReviewScores,
  favorites,
  addFavorites,
  favoriteWarning,
  onClose,
}: TriageViewProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  const previous = resumed?.job.config;
  const previousCriteria = previous?.mode === 'library' ? 'portfolio' : previous?.criteria ?? 'standout';
  const [directory, setDirectory] = useState(previous?.directory ?? initialDirectory);
  const [count, setCount] = useState(resumed?.job.photo_count ?? initialCount);
  const savedGrid = previous?.library ?? previous?.compare_library;
  const snapshot = savedGrid ?? library;
  const libraryDir = savedGrid ? previous?.directory : initialDirectory;
  const currentScores = directory === libraryDir ? snapshot : undefined;
  const offlineMode = appleVision && initialMode === 'quick'
    ? startTest ? 'apple' : 'apple-highlights'
    : initialMode;
  const [mode, setMode] = useState<TriageConfig['mode']>(
    previous?.mode ?? (currentScores ? 'library' : offlineMode),
  );
  const [chosenTarget, setTarget] = useState<string | null>(previous?.target ?? null);
  const standard = criteriaOptions.some(({ value }) => value === previousCriteria);
  const [criteria, setCriteria] = useState(standard ? previousCriteria : 'standout');
  const [groupSimilar, setGroupSimilar] = useState(previous?.group_similar ?? false);
  const [perFolder, setPerFolder] = useState(previous?.per_folder ?? false);
  const [includeBuiltins, setIncludeBuiltins] = useState(previous?.include_builtins ?? true);
  const [includeCurator, setIncludeCurator] = useState(previous?.include_curator ?? false);
  const [includeQwen, setIncludeQwen] = useState(previous?.include_qwen ?? false);
  const [testOpen, setTesting] = useState(
    startTest || !!(previous?.check_blind || previous?.keeper_folder),
  );
  const [checkResults, setCheckResults] = useState(false);
  const [comparison, setComparison] = useState<Comparison | null>(() => {
    if (previous?.keeper_folder && previous.keeper_folder_id && resumed) {
      return {
        kind: 'folder',
        path: previous.keeper_folder,
        folderId: previous.keeper_folder_id,
        count: resumed.job.keeper_count,
        travel: previous.other_edits_id && previous.layout_id
          ? {
              trips: resumed.job.keeper_count / 10,
              layout_id: previous.layout_id,
              other_edits_id: previous.other_edits_id,
            }
          : undefined,
      };
    }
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
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const {
    processing, savedOnly, status, results, selected, draft, startJob, cancel, toggle, resetJob,
  } = useTriageJob(resumed, setError);

  const supportsSiglip = appleVision && showSetup(models.siglip);
  const supportsCombined = supportsSiglip && showSetup(models['qwen-vision']);
  const supportsScenes = supportsCombined && showSetup(models['scene-models']);
  const hasScores = mode === 'quick' || mode === 'local';
  const sceneCoverage = mode === 'apple-scenes';
  const fiveTogether = mode === 'apple-five';
  const usesSceneModels = sceneCoverage || fiveTogether;
  const usesQwenVision = mode === 'apple-siglip-qwen' || usesSceneModels;
  const usesSiglip = mode === 'apple-siglip' || usesQwenVision;
  const editorMode = mode === 'apple-editor' || usesSiglip;
  const travelMode = mode === 'apple-highlights' || editorMode;
  const usesCurator = mode === 'curator' || mode === 'apple-curator' || mode === 'apple-editor';
  const keeperMode = isKeeperMode(mode);
  const onDevice = hasScores || keeperMode || mode === 'library';
  const requiredModels: ModelSetup[] = [];
  if (mode === 'local') requiredModels.push(models.qwen);
  if (usesCurator) requiredModels.push(models.curator);
  if (usesSiglip) requiredModels.push(models.siglip);
  if (usesQwenVision) requiredModels.push(models['qwen-vision']);
  if (usesSceneModels) requiredModels.push(models['scene-models']);
  const missingModels = requiredModels.filter((model) => !model.available);
  const modelsReady = missingModels.length === 0;
  const setupSettled = requiredModels.every(
    ({ status, pending }) => status && !pending && status.state !== 'installing',
  );
  // Both scene modes can replay a complete folder even if setup checks are unavailable.
  const canUseSaved = requireSaved
    ? onDevice
    : mode === 'quick' || usesSceneModels || ((mode === 'local' || keeperMode) && setupSettled);
  const partialSetup =
    usesQwenVision && !modelsReady && setupSettled && requiredModels.some((model) => model.available);
  const canStart = modelsReady || partialSetup;
  const compareModels = !requireSaved && onDevice && !!comparison && canStart;
  const source = mode === 'library' ? currentScores?.backend : mode;
  const extraMethods = [
    source !== 'quick' && 'Quick estimates',
    appleVision && (!mode.startsWith('apple') || editorMode) && 'Apple Vision',
  ]
    .filter(Boolean)
    .join(' and ');
  const testing = testOpen || comparison !== null;
  const travelTest = comparison?.kind === 'folder' ? comparison.travel : undefined;
  const needsReference = testing && !comparison;
  const offerCurator = models.curator.available && !usesCurator;
  const offerQwen = models.qwen.available && source !== 'local';
  const target = chosenTarget ?? (onDevice ? '30%' : '10%');
  const presets = fiveTogether ? ['5', ...percentagePresets] : percentagePresets;
  const split = perFolder && onDevice;
  const layout = useFolderLayout(
    split && !processing && !results && count ? directory : null,
    target,
  );
  const validTarget = targetSize(target, count) > 0;
  const keep = split ? layout.slots : targetSize(target, count);
  const changedTrips = !!travelTest && !!layout.id && layout.id !== travelTest.layout_id;
  const ready = validTarget && (!split || !!layout.id) && !changedTrips && (keep > 0 || !!comparison);
  const warning = split
    ? layout.folders.some(({ total, slots }) => slots * 10 > total * 3) &&
      'At least one folder would exceed its 30% limit.'
    : comparison && budgetWarning(count, keep, comparison.count);
  const receiving = status?.status === 'completed';
  const comparing = status?.progress?.phase === 'comparison';
  const finishing = status?.progress?.phase === 'finishing';
  const saved = selected.size > 0 && [...selected].every((id) => favorites.has(id));
  const smallList = results && results.final_selected <= 3;
  const added = results
    ? selected.size - results.selected_photos.filter((photo) => selected.has(photo.image_id)).length
    : 0;
  const custom = onDevice ? '' : customCriteria.trim();
  const libraryName = currentScores && libraryModels[currentScores.backend];
  const libraryLabel = currentScores
    ? `Library scores · ${libraryName} · ${currentScores.weight}% aesthetic / ${100 - currentScores.weight}% technical`
    : '';
  const criteriaLabel = mode === 'library'
    ? libraryLabel
    : keeperMode
    ? rankers[mode]
    : custom || criteriaOptions.find((option) => option.value === criteria)?.label;
  const modeHelp = {
    library: 'Uses the final scores in your library. No new model runs, uploads or charges.',
    quick: 'Estimates use image detail, color and exposure. No uploads.',
    apple:
      'Uses the visual appeal model built into macOS to rank photos without assigning library scores. No download, account or upload.',
    'apple-highlights':
      'Apple Vision compares scenes on this Mac. Capture times help spread picks across days. No download, account or upload.',
    'apple-siglip':
      'An experimental edit trained on blind AI picks from travel albums. SigLIP and Apple Vision rank the whole set offline without assigning library scores.',
    'apple-siglip-qwen':
      'Qwen Vision uses visual features to rank photos. It does not write critiques or library scores.',
    'apple-scenes':
      'PE-Core L14 and FGAesQ run together on this Mac. Your photos stay offline and your library scores stay unchanged.',
    'apple-five':
      'Uses the same models as Scene coverage. Your photos stay on this Mac and your library scores stay unchanged.',
    'apple-editor':
      'An experimental ranking trained on blind AI picks from public travel albums. Curator and Apple Vision compare photos on this Mac. Your photos stay offline.',
    'apple-curator':
      'Ranks photos offline using 75% Apple Vision and 25% Curator. Scores show relative position in this folder.',
    curator:
      'Curator ranks photos for a shortlist on your CPU. It works independently of Qwen and does not assign library scores.',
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
    if (results) dialog.current?.scrollTo(0, 0);
  }, [results]);

  function budgetSummary() {
    if (count > 2000) return 'Choose up to 2,000 distinct photos.';
    if (!count) return 'Choose a photo folder.';
    if (needsReference) return 'Add your picks before ranking.';
    if (!validTarget) return 'Enter a positive count or a percentage up to 100%.';
    if (split && !layout.id) return layout.error ? 'Check the folders above.' : 'Checking folders…';
    if (changedTrips) return 'Trip contents changed. Reopen the test.';
    if (!ready) return 'Choose a larger target to review at least one photo.';
    return `Review ${keep} of ${split ? layout.total : count}`;
  }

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
    layout.refresh();
    if (mode === 'library' && folder !== libraryDir) setMode(offlineMode);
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
    if (!directory) return;
    const folder = await window.electron.dialog.openDirectory('keepers');
    if (!folder) return;
    setComparison(null);
    setTesting(true);
    applyMatch(await checkKeeperFolder(directory, folder));
  }

  function applyMatch(matched: MatchedFolder | TravelTest) {
    setCount(matched.total_input);
    setComparison({
      kind: 'folder',
      path: matched.keeper_folder,
      count: matched.keeper_count,
      folderId: matched.keeper_folder_id,
      travel: 'trips' in matched ? matched : undefined,
    });
  }

  function loadTravel(test: TravelTest) {
    layout.refresh();
    setDirectory(test.directory);
    setTesting(true);
    applyMatch(test);
    setTarget('30%');
    setPerFolder(true);
    setGroupSimilar(false);
    setMode(supportsScenes ? 'apple-scenes' : appleVision ? 'apple' : 'quick');
    setCriteria('standout');
    setCustomCriteria('');
    setIncludeBuiltins(false);
    setIncludeCurator(false);
    setIncludeQwen(false);
    dialog.current?.scrollTo(0, 0);
  }

  function changeMode(next: TriageConfig['mode']) {
    setError('');
    if (perFolder) layout.refresh();
    setMode(next);
  }

  async function start(savedRequest = false) {
    if (!directory || !ready || needsReference || ((testing || requireSaved) && !onDevice)) return;
    const useSaved = requireSaved || savedRequest;
    const compare = compareModels && !useSaved;
    try {
      const config: TriageConfig = {
        mode,
        library: mode === 'library' ? currentScores : undefined,
        compare_library: onDevice && mode !== 'library' ? currentScores : undefined,
        directory,
        target,
        criteria: keeperMode ? 'keepers' : mode === 'library' ? 'portfolio' : custom || criteria,
        passes,
        saved_only: useSaved || undefined,
        group_similar: onDevice && groupSimilar,
        per_folder: split,
        layout_id: split ? layout.id : undefined,
        include_builtins: compare && !!extraMethods && includeBuiltins,
        include_curator: compare && offerCurator && includeCurator,
        include_qwen: compare && offerQwen && includeQwen,
        check_blind: onDevice && comparison?.kind === 'blind',
        blind_collection_id:
          onDevice && comparison?.kind === 'blind' ? comparison.collectionId : undefined,
        keeper_folder: onDevice && comparison?.kind === 'folder' ? comparison.path : undefined,
        keeper_folder_id:
          onDevice && comparison?.kind === 'folder' ? comparison.folderId : undefined,
        other_edits_id: split ? travelTest?.other_edits_id : undefined,
      };
      await startJob(config);
      onStarted(config);
    } finally {
      if (split) layout.refresh();
    }
  }

  function newTriage(check = false) {
    resetJob();
    setCheckResults(false);
    setError('');
    setNotice('');
    if (check) setTesting(true);
    dialog.current?.scrollTo(0, 0);
  }

  function close(showScores = false) {
    if (busy) return;
    if (processing) {
      void run(cancel);
      return;
    }
    if (showScores && results && directory && hasScores) onReviewScores(directory, mode);
    onClose();
  }

  async function copy() {
    if (!directory || !results) return;
    const dest = await window.electron.dialog.openDirectory('copy');
    if (!dest) return;
    const photos = [
      ...results.selected_photos,
      ...results.remaining_photos,
      ...results.unscored_photos,
    ].filter((item) => selected.has(item.image_id));
    if (photos.length !== selected.size) throw new Error('Review your selection before copying.');
    const copied = await copyPhotos(directory, dest, photos, {
      jobId: results.job_id,
      keeperFolder: comparison?.kind === 'folder' ? comparison.path : undefined,
    });
    alert(`Copied ${copied} photos to ${dest}`);
  }

  async function copyBlindChoices() {
    if (!directory || comparison?.kind !== 'blind') return;
    const destination = await window.electron.dialog.openDirectory('copy');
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
      <Copy size={14} /> {split ? 'Copy all my keepers' : 'Copy my keepers'}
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
      className={`m-auto rounded-2xl max-h-[92vh] overflow-y-auto scroll-pb-24 bg-gray-800 text-white border border-gray-700 backdrop:bg-black/70 text-sm ${blind ? 'w-[940px]' : !results ? 'w-[650px]' : smallList ? 'w-[780px]' : 'w-[1000px]'}`}
    >
      {blind && directory ? (
        <BlindReview
          directory={directory}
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
            <h2 className="flex gap-2 items-center text-lg font-semibold mr-auto">
              <Images className="text-violet-300" size={20} />
              {results ? 'Triage Complete' : 'Photo Triage'}
            </h2>
            {results && onDevice && !comparison && (
              <button
                type="button"
                className="control mr-3"
                aria-expanded={checkResults}
                disabled={busy}
                onClick={() => setCheckResults(!checkResults)}
              >
                <ListChecks size={17} /> Check my picks
              </button>
            )}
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
              {checkResults && (
                <section className="m-5 mb-0 rounded-lg bg-violet-300/10 p-4 leading-5">
                  <p>
                    Compare this ranking with your saved picks or a folder of originals you
                    kept. You've already seen suggestions, so new picks here are exploratory.
                  </p>
                  <p className="mt-1 text-gray-300">
                    This keeps your folder, method and review size. It resets the checkmarks
                    below. Favorite any changes you want to keep first.
                  </p>
                  <div className="mt-3 flex gap-3">
                    <button className="control primary" disabled={busy} onClick={() => newTriage(true)}>
                      Set up comparison
                    </button>
                    <button className="control" onClick={() => setCheckResults(false)}>
                      Back to shortlist
                    </button>
                  </div>
                </section>
              )}
              <div className="p-5">
                <p className="text-gray-300 mb-4 break-words">
                  {mode === 'quick' && 'Quick · '}
                  {mode === 'local' && 'Qwen · '}
                  {criteriaLabel} · {results.final_selected} of {results.total_input} shortlisted
                  {travelMode && !fiveTogether && ' · Different scenes first'}
                  {onDevice && groupSimilar && ' · One per burst first'}
                </p>
                <Shortlist
                  draft={draft}
                  mode={mode}
                  results={results}
                  compareLibrary={mode !== 'library' || groupSimilar ? currentScores : undefined}
                  target={target}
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
                  onClick={() => newTriage()}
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
                    {results.primary_ranking ? 'Open all photos' : 'Review scores'}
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
                {finishing
                  ? 'Opening your main shortlist after this photo. Completed reviews are saved.'
                  : comparing
                    ? 'Your main ranking is ready. Skip the remaining comparisons to open it after this photo. Completed reviews are saved.'
                    : savedOnly
                      ? 'Checking saved reviews. No models will run.'
                      : mode === 'local'
                        ? 'Qwen runs on this device. The first review loads the model. Completed reviews are saved.'
                        : keeperMode
                          ? `${rankers[mode]} ranks your photos offline and saves completed reviews.`
                          : mode === 'quick'
                            ? 'Checking local estimates and saved scores.'
                            : 'Reviewing contact sheets.'}
              </p>
              <div className="flex items-center gap-3">
                {status && (comparing || finishing) && (
                  <button
                    className="control primary"
                    disabled={busy || finishing}
                    onClick={() => run(() => skipComparisons(status.job_id))}
                  >
                    Skip extra comparisons
                  </button>
                )}
                <button
                  disabled={busy || receiving}
                  className="control"
                  onClick={() => run(cancel)}
                >
                  {comparing || finishing
                    ? 'Cancel triage'
                    : mode === 'local'
                      ? 'Stop after this photo'
                      : 'Cancel'}
                </button>
              </div>
            </div>
          ) : (
            <>
              <fieldset disabled={busy} className="min-w-0 space-y-5 px-6 py-5">
                <div className="flex items-center gap-3">
                  <FolderOpen className="shrink-0 text-gray-400" size={18} />
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-medium" title={directory || undefined}>
                      {travelTest
                        ? `Travel test · ${travelTest.trips} ${travelTest.trips === 1 ? 'trip' : 'trips'}`
                        : directory?.split(/[\\/]/).pop() || 'Choose a folder'}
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
                {onDevice && (
                  comparison ? (
                    <div className="flex items-center gap-3 rounded-lg bg-violet-300/10 px-3 py-2">
                      <span className="mr-auto text-violet-200 truncate">
                        {comparison.kind === 'blind'
                          ? `Testing against ${comparison.count} sealed ${comparison.count === 1 ? 'keeper' : 'keepers'}`
                          : travelTest?.other_edits_id
                            ? 'All three AI edits · First edit sets the target'
                            : `Testing against ${comparison.path.split(/[\\/]/).pop()}`}
                      </span>
                      {comparison.kind === 'folder' && (
                        <>
                          <span className="shrink-0 text-gray-200">
                            {comparison.count} matched{' '}
                            {comparison.count === 1 ? 'keeper' : 'keepers'}
                          </span>
                          <button
                            className="text-sm shrink-0 text-violet-300 hover:underline"
                            onClick={() => run(useFolder)}
                          >
                            Change folder
                          </button>
                        </>
                      )}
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
                      className="rounded-lg border border-gray-700 p-3 open:border-violet-300/50 open:bg-violet-300/5"
                    >
                      <summary className="cursor-pointer font-medium text-violet-300">
                        Check my picks
                      </summary>
                      <ReferenceOptions
                        directory={directory}
                        count={count}
                        run={run}
                        onReview={beginReview}
                        onFolder={useFolder}
                        onMatch={applyMatch}
                        onTravel={loadTravel}
                        onSkip={() => setTesting(false)}
                      />
                    </details>
                  )
                )}
                <label className="flex justify-between gap-3 items-center font-medium">
                  Triage mode
                  <select
                    className="control"
                    disabled={busy}
                    value={mode}
                    onChange={(event) => changeMode(event.target.value as TriageConfig['mode'])}
                  >
                    {currentScores && <option value="library">Library scores · {libraryName}</option>}
                    <optgroup label="Offline shortlist">
                      {(supportsSiglip || mode === 'apple-siglip') && (
                        <option value="apple-siglip">{rankers['apple-siglip']}</option>
                      )}
                      {(supportsCombined || mode === 'apple-siglip-qwen') && (
                        <option value="apple-siglip-qwen">{rankers['apple-siglip-qwen']}</option>
                      )}
                      {(supportsScenes || usesSceneModels) && (
                        <>
                          <option value="apple-scenes">{rankers['apple-scenes']}</option>
                          <option value="apple-five">{rankers['apple-five']}</option>
                        </>
                      )}
                      {appleVision && (
                        <option value="apple-editor">{rankers['apple-editor']} · Curator</option>
                      )}
                      {appleVision && (
                        <option value="apple-highlights">{rankers['apple-highlights']} · Apple Vision</option>
                      )}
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
                    <optgroup label="Paid cloud review" disabled={testing || requireSaved}>
                      <option value="account">AI with account credits</option>
                      <option value="openrouter">AI with OpenRouter key</option>
                    </optgroup>
                  </select>
                </label>
                {sceneCoverage ? (
                  <p className="-mt-2 text-sm leading-5 text-gray-300">
                    Keeps the first 15% in SigLIP + Qwen order, then compares subjects and
                    similar scenes. Try it at 30%. For a five-photo edit,{' '}
                    <button
                      type="button"
                      className="text-violet-300 hover:underline"
                      onClick={() => changeMode('apple-five')}
                    >
                      try Five together
                    </button>. For 5% or 10%,{' '}
                    <button
                      type="button"
                      className="text-violet-300 hover:underline"
                      onClick={() => changeMode('apple-siglip-qwen')}
                    >
                      use SigLIP + Qwen
                    </button>{' '}
                    alone.
                  </p>
                ) : fiveTogether ? (
                  <div className="-mt-2 text-sm leading-5 text-gray-300">
                    Chooses the first five photos as a set. It can reorder only the first 30
                    photos or 30% of the folder, whichever is smaller. With grouping off, the
                    30% shortlist contains the same photos as Scene coverage. Folders under
                    20 photos keep the Scene coverage order.{' '}
                    {(!testing || comparison) && <SelectionReport replay="twelve" />}
                  </div>
                ) : travelMode && (
                  <p className="-mt-2 text-sm leading-5 text-gray-300">
                    The first 5% favors different scenes and moments. As you review more,
                    strong photos from the same scene can return.
                  </p>
                )}
                {!requireSaved && partiallyScored && directory === initialDirectory && !currentScores && !testing && (
                  <p className="-mt-2 text-sm leading-5 text-gray-300">
                    This folder is partly scored. Triage ranks it separately. To use Library scores,
                    finish scoring every photo in the grid first.
                  </p>
                )}
                {currentScores && (
                  <p className="-mt-2 text-sm leading-5 text-gray-300">
                    {mode === 'library'
                      ? `${currentScores.weight}% aesthetic / ${100 - currentScores.weight}% technical. ` +
                        (groupSimilar || split
                          ? 'Grouping or separate folder limits can change the order.'
                          : 'Highest scores first across the entire folder. Exact copies count once.')
                      : 'This method ranks photos separately. Choose Library scores to match your grid.'}
                  </p>
                )}
                {requireSaved && (
                  <p className="text-sm leading-5 text-violet-200">
                    Saved only is on. Every photo needs saved scores for this method.
                    No new reviews or extra comparisons will run.
                  </p>
                )}
                {!requireSaved && requiredModels.length === 1 && (
                  <LocalModel key={mode} setup={requiredModels[0]} />
                )}
                {!requireSaved && requiredModels.length > 1 && (
                  <div className="-mt-2 divide-y divide-gray-700 rounded-xl border border-gray-700 bg-gray-900 px-4">
                    <p className="py-2.5 text-gray-300">
                      <span className="font-medium text-violet-300">Experimental</span> ·{' '}
                      {partialSetup ? (
                        <>
                          Start Triage needs saved reviews from{' '}
                          {missingModels.map((model) => model.name).join(' and ')} for every photo.
                          Only installed models can fill gaps.
                        </>
                      ) : modelsReady ? (
                        'Ready to rank offline with Apple Vision.'
                      ) : usesSceneModels ? (
                        'For new photos, set up all three to run offline with Apple Vision.'
                      ) : (
                        'New photos need both models. They run offline with Apple Vision.'
                      )}
                    </p>
                    {requiredModels.map((setup) => (
                      <LocalModel key={setup.model} setup={setup} paired />
                    ))}
                  </div>
                )}
                {fiveTogether ? (
                  <p className="-mt-2 text-sm leading-5 text-gray-300">
                    {requireSaved
                      ? 'Older reviews can lack the scene details Five together needs.'
                      : '“Use saved reviews” needs extra scene details that “Start Triage” saves in this mode. The first run may revisit photos with older reviews.'}{' '}
                    <button
                      type="button"
                      className="text-violet-300 hover:underline"
                      onClick={() => changeMode('apple-scenes')}
                    >
                      Switch to Scene coverage
                    </button>{' '}
                    to use those reviews as they are.
                  </p>
                ) : !requireSaved && canUseSaved && !modelsReady && (
                  <p className="-mt-2 text-sm text-gray-300">
                    {usesQwenVision
                      ? '“Use saved reviews” needs results from every model and Apple Vision for each photo.'
                      : 'Choose “Use saved reviews” to skip new analysis and extra comparisons. Every photo needs a saved review.'}
                  </p>
                )}
                <fieldset>
                  <legend className="font-medium mb-2">Keep</legend>
                  <div className={`grid gap-2 ${fiveTogether ? 'grid-cols-6' : 'grid-cols-5'}`}>
                    {presets.map((value) => (
                      <button
                        key={value}
                        className={`control ${value === target ? 'primary' : ''}`}
                        aria-pressed={value === target}
                        onClick={() => setTarget(value)}
                      >
                        {value === '5' ? '5 photos' : `Top ${value}`}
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
                  {onDevice && (
                    <label className="mt-3 flex items-center gap-2 cursor-pointer">
                      <input
                        type="checkbox"
                        className="accent-violet-300"
                        checked={perFolder}
                        disabled={!!travelTest}
                        onChange={(e) => {
                          layout.refresh();
                          setPerFolder(e.target.checked);
                        }}
                      />
                      Rank each folder separately
                    </label>
                  )}
                  {split && (
                    <div className="mt-2 rounded-lg bg-gray-900 p-3 text-xs text-gray-300">
                      Each folder gets its own limit for photos directly inside it. Percentages
                      round down, even to zero. Unused slots stay in that folder.
                      {testing && ' Folders without keepers have no recall result.'}
                      {layout.error ? (
                        <p role="alert" className="mt-2 text-amber-200">
                          {layout.error}{' '}
                          <button className="underline" onClick={layout.refresh}>
                            Retry
                          </button>
                        </p>
                      ) : layout.id ? (
                        <ul
                          aria-label="Review limits"
                          className="mt-2 max-h-32 overflow-y-auto divide-y divide-gray-800"
                        >
                          {layout.folders.map(({ name, slots, total }) => (
                            <li
                              key={name}
                              className="flex items-center justify-between gap-3 py-1.5"
                            >
                              <span className="break-all">{folderLabel(name)}</span>
                              <span
                                className={
                                  slots === 0 || slots * 10 > total * 3
                                    ? 'shrink-0 text-amber-200'
                                    : 'shrink-0 tabular-nums text-gray-100'
                                }
                              >
                                {validTarget ? slots : '–'} of {total}
                              </span>
                            </li>
                          ))}
                        </ul>
                      ) : (
                        count > 0 && (
                          <p className="mt-2" role="status">
                            Checking folders…
                          </p>
                        )
                      )}
                    </div>
                  )}
                </fieldset>
                {!keeperMode && mode !== 'library' && (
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
                    <label className="flex items-start gap-2 cursor-pointer">
                      <input
                        type="checkbox"
                        className="mt-1 accent-violet-300"
                        checked={groupSimilar}
                        onChange={(e) => setGroupSimilar(e.target.checked)}
                      />
                      <span>
                        Show one per burst first
                        <span className="block text-xs text-gray-400">
                          {groupSimilar
                            ? 'Grouping can move a keeper down the list. Open similar frames on a pick to compare the other takes.'
                            : 'Reduce repeats, including reframed shots taken up to 15 seconds apart.'}
                        </span>
                      </span>
                    </label>
                    {compareModels && extraMethods && (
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
                            {source === 'quick'
                              ? 'Adds time on the first run.'
                              : 'Quick estimates also save scores in your library.'}{' '}
                            No downloads or extra photos to review.
                          </span>
                        </span>
                      </label>
                    )}
                    {compareModels && (offerCurator || offerQwen) && (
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
                            Compare with Qwen critiques
                          </label>
                        )}
                        <p className="w-full text-xs text-gray-400">
                          Uses installed models for missing reviews only.
                          {offerQwen && ' Qwen critiques save library scores and can take minutes or hours.'}
                        </p>
                      </div>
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
                {mode === 'apple-siglip-qwen' && (
                  <details className="-mt-3 text-gray-300">
                    <summary className="cursor-pointer text-violet-300">
                      How it did on 23 trips
                    </summary>
                    <p className="mt-2 leading-5">
                      With grouping off, the first 30% included 184 of 230 independent AI
                      picks (80%). Seven trips reached 9 of 10. SigLIP alone found 173.
                      At 5%, the app and editor shared 49 of their 115 strongest picks.
                    </p>
                  </details>
                )}
                {sceneCoverage && (
                  <div className="-mt-3 text-gray-300 leading-5">
                    <p className="mb-2">
                      On the 15 Scene coverage test trips, reviewing 30% with grouping off found 126 of
                      150 independent AI picks (84%). Eight trips reached 9 of 10.
                      The first five matched 30 of the editor’s 75 strongest picks.
                    </p>
                    <SelectionReport replay="history" />
                  </div>
                )}
              </fieldset>
              <div className="sticky bottom-0 flex gap-4 justify-between items-center border-t border-gray-700 p-5 bg-gray-800">
                <div className="text-gray-300">
                  {budgetSummary()}
                  {warning && (
                    <p className="text-xs text-amber-200" role="status">
                      {warning}
                    </p>
                  )}
                </div>
                <div className="flex items-center gap-2">
                  {canUseSaved && directory && ready && count > 0 && count <= 2000 && (
                    <button
                      className={requireSaved ? 'control primary' : 'control'}
                      disabled={busy || needsReference}
                      title="Require saved reviews for every photo and skip new analysis and extra comparisons"
                      onClick={() => run(() => start(true))}
                    >
                      Use saved reviews
                    </button>
                  )}
                  {!requireSaved && (
                    <button
                      onClick={() => run(start)}
                      disabled={
                        !directory ||
                        !count ||
                        count > 2000 ||
                        !ready ||
                        needsReference ||
                        busy ||
                        !canStart
                      }
                      className="control primary"
                    >
                      {busy ? 'Working…' : 'Start Triage'}
                    </button>
                  )}
                </div>
              </div>
            </>
          )}
        </>
      )}
    </dialog>
  );
}
