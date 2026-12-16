import { useEffect, useEffectEvent, useState } from 'react';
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
import { getBaseUrl, previewUrl } from '../../services/sidecar';

interface BlindReviewProps {
  photos: ImageRecord[];
  collectionId: string;
  onFinish: (keepers: string[]) => Promise<void>;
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

function ReviewSession({ photos, collectionId, onBack, onFinish }: BlindReviewProps) {
  const key = `photoscore:blind:v1:${collectionId}`;
  const [choices, setChoices] = useState(() => readDraft(key, photos));
  const [index, setIndex] = useState(() => {
    const next = photos.findIndex((p) => !Object.hasOwn(choices, p.image_id));
    return next === -1 ? photos.length : next;
  });
  const [base, setBase] = useState('');
  const [preview, setPreview] = useState<'loading' | 'ready' | 'failed' | 'manual'>('loading');
  const [saving, setSaving] = useState(false);
  const [unsaved, setUnsaved] = useState(false);
  const [error, setError] = useState('');
  const current = photos[index];
  const keepers = photos.filter((p) => choices[p.image_id]).map((p) => p.image_id);
  const completed = Object.keys(choices).length;
  const canDecide = current && (preview === 'ready' || preview === 'manual');
  const canFinish = !current && completed === photos.length && keepers.length > 0;

  useEffect(() => {
    if (!current || base || preview !== 'loading') return;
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
    setPreview('loading');
    setIndex(to);
  }

  function choose(keep: boolean) {
    if (!canDecide || saving) return;
    const next = { ...choices, [current.image_id]: keep };
    setChoices(next);
    try {
      localStorage.setItem(key, JSON.stringify(next));
      setUnsaved(false);
    } catch {
      setUnsaved(true);
    }
    move(index + 1);
  }

  async function finish() {
    if (!canFinish || saving) return;
    setSaving(true);
    setError('');
    try {
      await onFinish(keepers);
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
    if (!['k', 'p', 'backspace', 'escape'].includes(code)) return;
    event.preventDefault();
    if (saving || event.repeat) return;
    if (code === 'escape') onBack();
    else if (code === 'backspace') {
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
          <p className="text-gray-400 text-xs">Choose your keepers before seeing the shortlist.</p>
        </div>
        <p aria-live="polite" className="flex items-center gap-4 tabular-nums">
          <span className="text-gray-300">
            {current ? `Photo ${index + 1} of ${photos.length}` : `${completed} reviewed`}
          </span>
          <span className="text-violet-300 font-medium">{keepers.length} kept</span>
        </p>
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
                  onClick={() => {
                    setBase('');
                    setPreview('loading');
                  }}
                >
                  Retry preview
                </button>
                <button
                  className="control"
                  onClick={() => {
                    window.electron.shell.showItemInFolder(current.file_path);
                    setPreview('manual');
                  }}
                >
                  <FolderOpen size={16} />
                  Show in folder
                </button>
              </div>
            </div>
          ) : (
            <>
              {preview === 'loading' && (
                <LoaderCircle aria-label="Loading photo" className="animate-spin text-gray-400" />
              )}
              {base && (
                <img
                  key={current.image_id}
                  alt={current.filename}
                  draggable={false}
                  className="absolute inset-0 w-full h-full object-contain"
                  src={previewUrl(base, current, 1800, true)}
                  onLoad={() => setPreview('ready')}
                  onError={() => setPreview('failed')}
                />
              )}
            </>
          )
        ) : (
          <div className="text-center max-w-md px-5 space-y-3">
            <Lock className="mx-auto text-violet-300" size={26} />
            <h3 className="text-2xl font-semibold">Seal your choices?</h3>
            <p className="text-gray-300 leading-relaxed">
              {keepers.length
                ? `You kept ${keepers.length} of ${photos.length}. Sealing locks these choices for this test. You can still go back to revise them now.`
                : 'You passed on every photo. The test needs at least one keeper to measure recall. You can go back or leave this review unfinished.'}
            </p>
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
