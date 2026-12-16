import { Check, FolderOpen, Images, Monitor, Sparkles } from 'lucide-react';
import { Modal } from './Modal';
import type { Photo } from './scoring';

type DialogProps = { close: () => void };

export function ImportDialog({
  demo,
  chooseFiles,
  chooseFolder,
  close,
}: DialogProps & {
  demo: boolean;
  chooseFiles: () => void;
  chooseFolder: () => void;
}) {
  return (
    <Modal title="Import photos" close={close}>
      <p>
        Drop photos or a folder here, or choose files from your device. JPEG, PNG, WebP, AVIF and
        HEIC are supported.
      </p>
      <div className="choices">
        <button className="action primary" onClick={chooseFiles}>
          <Images />
          Choose photos
        </button>
        <button className="action" onClick={chooseFolder}>
          <FolderOpen />
          Choose folder
        </button>
      </div>
      <p>
        <Monitor /> Local analysis saves resized previews and scores in this browser. Originals stay
        on your device. {demo && 'Your photos will replace the samples.'}
      </p>
    </Modal>
  );
}

interface SettingsProps extends DialogProps {
  mix: number | null;
  changeWeight: (value: number | null) => void;
  csvMode: boolean;
  demo: boolean;
  busy: boolean;
  clear: () => void;
}

export function ScoringSettings({
  mix,
  changeWeight,
  csvMode,
  demo,
  busy,
  clear,
  close,
}: SettingsProps) {
  return (
    <Modal title="Scoring settings" close={close}>
      {csvMode && (
        <p>
          {mix === null ? 'Showing saved CSV scores.' : 'Showing recalculated scores.'} Moving the
          slider applies the default attribute weights and thresholds.
        </p>
      )}
      <p>
        Adjust the balance to rerank photos instantly. Very low sharpness and exposure still reduce
        the final score.
      </p>
      <div className="line">
        <b>Aesthetic {mix ?? 60}%</b>
        <b>Technical {100 - (mix ?? 60)}%</b>
      </div>
      <input
        type="range"
        aria-label="Aesthetic weight"
        value={mix ?? 60}
        onChange={(e) => changeWeight(Number(e.target.value))}
      />
      <div className="line">
        <button className="action" onClick={() => changeWeight(null)}>
          {csvMode ? 'Restore CSV scores' : 'Reset weights'}
        </button>
        <button className="action primary" onClick={close}>
          <Check />
          Done
        </button>
      </div>
      <section>
        <h4>
          <Monitor />
          Private workspace
        </h4>
        {csvMode ? (
          <p>
            Previews come from your local viewer. Favorites and weight adjustments last until you
            reload. Export to save them.
          </p>
        ) : (
          <p>
            {demo ? 'Sample photos have illustrative scores and written critiques. ' : ''}Local
            estimates use edges, contrast and brightness. They can miss artistic intent. Previews
            and results stay in this browser unless you request AI review.
          </p>
        )}
        <p>Use ← and → to browse, F to favorite and Esc to exit the expanded view.</p>
        {!csvMode && !demo && (
          <button className="action danger" disabled={busy} onClick={clear}>
            Clear library
          </button>
        )}
        {!csvMode && (
          <div className="line">
            <a href="/downloads" target="_blank" rel="noopener noreferrer">
              Get desktop app
            </a>
            {import.meta.env.VITE_SUPABASE_URL && import.meta.env.VITE_SUPABASE_ANON_KEY && (
              <a href="/cloud">Open cloud account</a>
            )}
          </div>
        )}
      </section>
    </Modal>
  );
}

interface ReviewProps extends DialogProps {
  photo: Photo;
  pending: Photo[];
  review: (items: Photo[], key: string) => void;
}

export function ReviewDialog({ photo, pending, review, close }: ReviewProps) {
  return (
    <Modal title="AI critique" close={close}>
      <p>
        Send resized JPEG previews to Gemini 3.1 Flash Lite via OpenRouter. Each photo uses one paid
        request. Successful reviews replace local estimates and are saved in this browser.
      </p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const data = new FormData(e.currentTarget);
          const key = String(data.get('key')).trim();
          if (!key) return;
          review(data.get('scope') === 'all' ? pending : [photo], key);
          close();
        }}
      >
        <label>
          OpenRouter API key
          <input name="key" type="password" autoComplete="off" required pattern=".*\S.*" />
        </label>
        <small>Used for this batch only. Never saved by PhotoScore.</small>
        <select name="scope" aria-label="Photos to review">
          <option value="one">Current photo</option>
          {pending.length > 1 && (
            <option value="all">All {pending.length} unreviewed photos in this view</option>
          )}
        </select>
        <button className="action primary">
          <Sparkles />
          Send for review
        </button>
      </form>
      <p>
        For offline critiques and triage, choose Local AI in the{' '}
        <a href="/downloads" target="_blank" rel="noopener noreferrer">
          desktop app
        </a>{' '}
        (v0.4 or newer). Download Qwen3-VL 2B there once and keep your photos on your device.
      </p>
    </Modal>
  );
}
