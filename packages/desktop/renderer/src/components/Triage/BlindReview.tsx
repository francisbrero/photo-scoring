import { useCallback, useEffect, useEffectEvent, useState } from 'react';
import {
  ArrowLeft,
  Check,
  FolderOpen,
  ImageOff,
  LoaderCircle,
  Lock,
  Minus,
  Undo2,
} from 'lucide-react';
import type { ImageRecord } from '../../types/photo';
import { getBaseUrl, getBlindCollection, previewUrl } from '../../services/sidecar';
import { ReviewImage } from './ReviewPreview';
import { PhotoDetail, ZoomButton } from './PhotoDetail';
import { center, photoPoint, type Point } from './photoPoint';

interface BlindReviewProps {
  directory: string;
  photos: ImageRecord[];
  collectionId: string;
  previouslyRanked: boolean;
  onFinish: (keepers: string[], passes: string[]) => Promise<void>;
  onBack: () => void;
}

type Choices = Record<string, boolean>;

function readDraft(key: string, photos: ImageRecord[]): Choices {
  try {
    const stored = JSON.parse(localStorage.getItem(key) ?? '{}');
    const ids = new Set(photos.map((p) => p.image_id));
    if (
      stored &&
      typeof stored === 'object' &&
      !Array.isArray(stored) &&
      Object.entries(stored).every(([id, choice]) => ids.has(id) && typeof choice === 'boolean')
    )
      return stored;
  } catch {
    // Discard unreadable drafts. A failed write is reported alongside the controls.
  }
  return {};
}

export function BlindReview(props: BlindReviewProps) {
  return <ReviewSession key={props.collectionId} {...props} />;
}

function ReviewSession({
  directory,
  photos: files,
  collectionId,
  previouslyRanked,
  onBack,
  onFinish,
}: BlindReviewProps) {
  const key = `photoscore:blind:v1:${collectionId}`;
  const [choices, setChoices] = useState(() => readDraft(key, files));
  const [photos, setPhotos] = useState(() => {
    // Keep completed decisions in draft order for Backspace. Renames can move
    // unseen files ahead of them in the freshly discovered list.
    const position = new Map(Object.keys(choices).map((id, i) => [id, i]));
    if (!position.size) return files;
    return [...files].sort(
      (a, b) =>
        (position.get(a.image_id) ?? files.length) - (position.get(b.image_id) ?? files.length),
    );
  });
  const [index, setIndex] = useState(() => Object.keys(choices).length);
  const [base, setBase] = useState('');
  const [detail, setDetail] = useState<Point | null>(null);
  const zoom = () => setDetail(detail ? null : center);
  const [preview, setPreview] = useState<'loading' | 'ready' | 'failed' | 'manual'>('loading');
  const [saving, setSaving] = useState(false);
  const [includePassed, setIncludePassed] = useState(false);
  const [unsaved, setUnsaved] = useState(false);
  const [error, setError] = useState('');
  const current = photos[index];
  const keepers = photos.filter((p) => choices[p.image_id]).map((p) => p.image_id);
  const completed = Object.keys(choices).length;
  const canDecide = current && !saving && (preview === 'ready' || preview === 'manual');
  const canFinish = !current && completed === photos.length && keepers.length > 0;
  const allDecided = completed === photos.length;
  const showAll = includePassed || !keepers.length;
  const nextPhoto = !allDecided && preview === 'ready' ? photos[index + 1] : undefined;
  // The next preview may already have loaded while hidden. Promote the same
  // element so it never needs a second decode or another trip to the sidecar.
  const checkPreview = useCallback((image: HTMLImageElement | null) => {
    if (image?.complete) setPreview(image.naturalWidth ? 'ready' : 'failed');
  }, []);

  useEffect(
    () =>
      window.electron.sidecar.onRestart(() => {
        setBase('');
        setPreview('loading');
      }),
    [],
  );

  useEffect(() => {
    if (base || preview !== 'loading') return;
    let active = true;
    getBaseUrl()
      .then((url) => {
        if (active) setBase(url);
      })
      .catch(() => {
        if (active) setPreview('failed');
      });
    return () => {
      active = false;
    };
  }, [base, current, preview]);

  function move(to: number) {
    setError('');
    setDetail(null);
    setPreview('loading');
    setIndex(to);
  }

  function choose(keep: boolean) {
    if (!canDecide) return;
    const next = { ...choices, [current.image_id]: keep };
    setChoices(next);
    try {
      localStorage.setItem(key, JSON.stringify(next));
      setUnsaved(false);
    } catch {
      setUnsaved(true);
    }
    move(allDecided ? photos.length : index + 1);
  }

  async function showOriginal() {
    // A failed preview can mean the file was moved or replaced. Resolve the
    // current content ID again before enabling a manual keep/pass decision.
    setSaving(true);
    setError('');
    setPreview('failed');
    try {
      const fresh = await getBlindCollection(directory);
      if (fresh.collection_id !== collectionId || fresh.saved_count !== null) {
        throw Error('This collection changed. Return to triage and reopen the blind review.');
      }
      const byId = new Map(fresh.photos.map((p) => [p.image_id, p]));
      const updated = photos.map((p) => byId.get(p.image_id)!);
      setPhotos(updated);
      if (updated[index].file_path !== current.file_path) {
        move(index);
        setError('This photo moved. Its preview and file name have been refreshed.');
        return;
      }
      window.electron.shell.showItemInFolder(current.file_path);
      setPreview('manual');
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not verify the original.');
    } finally {
      setSaving(false);
    }
  }

  async function finish() {
    if (!canFinish || saving) return;
    setSaving(true);
    setError('');
    try {
      const passes = photos.filter((p) => choices[p.image_id] === false).map((p) => p.image_id);
      await onFinish(keepers, passes);
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : 'Could not save your choices. Try again.',
      );
      setSaving(false);
      return;
    }
    try {
      localStorage.removeItem(key);
    } catch {
      // The completed reference has already been saved by the parent.
    }
  }

  const shortcut = useEffectEvent((event: KeyboardEvent) => {
    if (event.altKey || event.ctrlKey || event.metaKey || event.isComposing) return;
    const code = event.key.toLowerCase();
    if (!['k', 'p', 'z', 'backspace', 'escape'].includes(code)) return;
    event.preventDefault();
    if (saving || event.repeat) return;
    if (code === 'z') {
      if (current && preview === 'ready') zoom();
    } else if (code === 'escape') {
      if (detail) setDetail(null);
      else if (current && allDecided) move(photos.length);
      else onBack();
    } else if (code === 'backspace') {
      if (index > 0) move(index - 1);
    } else choose(code === 'k');
  });

  useEffect(() => {
    const handler = (e: KeyboardEvent) => shortcut(e);
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, []);

  return (
    <section aria-label="Blind review" className="flex flex-col h-[min(90vh,820px)]">
      <header className="flex items-center px-5 py-4 gap-4">
        <button
          className="tool"
          aria-label="Back to triage"
          title="Back to triage (Esc)"
          disabled={saving}
          onClick={onBack}
        >
          <ArrowLeft size={18} />
        </button>
        <div className="mr-auto">
          <h2 className="font-semibold text-lg">Blind review</h2>
          {previouslyRanked ? (
            <p className="text-amber-200 text-xs">
              Previously ranked on this device, in part or in full. These results will be
              exploratory.
            </p>
          ) : (
            <p className="text-gray-400 text-xs">
              Choose your keepers before seeing the shortlist.
            </p>
          )}
        </div>
        <p aria-live="polite" className="flex items-center gap-4 tabular-nums">
          <span className="text-gray-300">
            {current ? `Photo ${index + 1} of ${photos.length}` : `${completed} reviewed`}
          </span>
          <span className="text-violet-300 font-medium">{keepers.length} kept</span>
        </p>
        {current && preview === 'ready' && <ZoomButton active={!!detail} toggle={zoom} />}
      </header>
      <progress
        aria-label="Photos reviewed"
        max={photos.length}
        value={completed}
        className="w-full h-1 accent-violet-300"
      />
      <div className="relative min-h-0 flex-1 bg-gray-950 grid place-items-center">
        {current ? (
          preview === 'failed' || preview === 'manual' ? (
            <div className="text-center space-y-3">
              <ImageOff className="mx-auto text-gray-400" size={28} />
              <p role="alert">Preview unavailable. Check the original before you choose.</p>
              <div className="flex gap-3 justify-center">
                <button
                  className="control"
                  disabled={saving}
                  onClick={() => {
                    setError('');
                    setBase('');
                    setPreview('loading');
                  }}
                >
                  Retry preview
                </button>
                <button className="control" disabled={saving} onClick={showOriginal}>
                  <FolderOpen size={16} />
                  {saving ? 'Checking original…' : 'Show in folder'}
                </button>
              </div>
            </div>
          ) : (
            <>
              {preview === 'loading' && (
                <LoaderCircle aria-label="Loading photo" className="animate-spin text-gray-400" />
              )}
              {base &&
                [current, nextPhoto].map((photo) => {
                  if (!photo) return null;
                  const visible = photo === current;
                  return (
                    <img
                      key={photo.image_id}
                      ref={visible ? checkPreview : undefined}
                      alt={visible ? photo.filename : ''}
                      hidden={!visible}
                      draggable={false}
                      className="absolute inset-0 w-full h-full object-contain cursor-zoom-in"
                      onClick={(event) => setDetail(photoPoint(event))}
                      src={previewUrl(base, photo, 1800, true)}
                      onLoad={visible ? () => setPreview('ready') : undefined}
                      onError={visible ? () => setPreview('failed') : undefined}
                    />
                  );
                })}
              {detail && (
                <PhotoDetail
                  base={base}
                  photo={current}
                  point={detail}
                  close={() => setDetail(null)}
                />
              )}
            </>
          )
        ) : (
          <div className="flex flex-col w-full h-full min-h-0 p-5 gap-4">
            <div className="flex items-center justify-between gap-4">
              <div>
                <h3 className="text-lg font-semibold">Check your choices</h3>
                <p className="text-gray-300 text-sm">
                  {keepers.length
                    ? 'Open any photo to reconsider. Sealing locks your choices for this test.'
                    : 'You passed on every photo. A keeper test needs at least one pick.'}
                </p>
              </div>
              {keepers.length > 0 && keepers.length < completed && (
                <label className="flex items-center gap-2 text-sm shrink-0">
                  <input
                    type="checkbox"
                    checked={includePassed}
                    className="accent-violet-400"
                    onChange={(event) => setIncludePassed(event.target.checked)}
                  />
                  Include passed photos
                </label>
              )}
            </div>
            <div
              role="group"
              aria-label="Your choices"
              className="min-h-0 overflow-auto grid gap-3 content-start grid-cols-[repeat(auto-fill,minmax(170px,1fr))]"
            >
              {photos.map((photo, i) => {
                const kept = choices[photo.image_id];
                if (!showAll && !kept) return null;
                return (
                  <button
                    key={photo.image_id}
                    aria-label={`Reconsider ${photo.filename}, ${kept ? 'kept' : 'passed'}`}
                    disabled={saving}
                    onClick={() => move(i)}
                    className="bg-gray-900 rounded-lg overflow-hidden border border-gray-700 hover:border-violet-300 focus-visible:border-violet-300"
                  >
                    <ReviewImage key={base} base={base} photo={photo} />
                    <span className="flex items-center gap-2 justify-between text-xs px-2 py-2">
                      <span className="truncate">{photo.filename}</span>
                      <span className={kept ? 'text-violet-300' : 'text-gray-400'}>
                        {kept ? 'Kept' : 'Passed'}
                      </span>
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </div>
      {unsaved && (
        <p role="alert" className="text-amber-200 px-5 pt-3">
          Draft unavailable. Finish before leaving or your latest choices will be lost.
        </p>
      )}
      {error && (
        <p role="alert" className="text-rose-300 px-5 pt-3 break-words">
          {error}
        </p>
      )}
      <footer className="flex items-center gap-3 px-5 py-4">
        <div className="min-w-0 mr-auto">
          {current && (
            <p className="truncate" title={current.relative_path}>
              {current.filename}
            </p>
          )}
          <p className="text-xs text-gray-400 mt-1">
            {unsaved
              ? 'Draft in memory'
              : completed
                ? 'Draft saved on this device'
                : 'Progress saves on this device'}
          </p>
        </div>
        <button
          className="control"
          aria-label="Previous photo"
          aria-keyshortcuts="Backspace"
          title="Previous photo (Backspace)"
          disabled={!index || saving}
          onClick={() => move(index - 1)}
        >
          <Undo2 size={16} /> Back <kbd className="text-gray-400">⌫</kbd>
        </button>
        {current ? (
          <>
            <button
              className={`control min-w-28 ${choices[current.image_id] === false ? 'primary' : ''}`}
              aria-label="Pass"
              aria-keyshortcuts="P"
              aria-pressed={choices[current.image_id] === false}
              disabled={!canDecide}
              onClick={() => choose(false)}
            >
              <Minus size={16} /> Pass{' '}
              <kbd className="text-xs border border-current/30 rounded px-1 opacity-70">P</kbd>
            </button>
            <button
              className={`control min-w-28 ${choices[current.image_id] === true ? 'primary' : ''}`}
              aria-label="Keep"
              aria-keyshortcuts="K"
              aria-pressed={choices[current.image_id] === true}
              disabled={!canDecide}
              onClick={() => choose(true)}
            >
              <Check size={16} /> Keep{' '}
              <kbd className="text-xs border border-current/30 rounded px-1 opacity-70">K</kbd>
            </button>
          </>
        ) : (
          <button className="control primary" disabled={!canFinish || saving} onClick={finish}>
            {saving ? <LoaderCircle className="animate-spin" size={16} /> : <Lock size={16} />}
            {saving ? 'Saving…' : 'Seal choices'}
          </button>
        )}
      </footer>
    </section>
  );
}
