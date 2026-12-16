import { useMemo, useState } from 'react';
import {
  ArrowDownWideNarrow,
  Download,
  FolderHeart,
  ListFilter,
  SlidersHorizontal,
  X,
} from 'lucide-react';
import {
  exportCsv,
  loadWeight,
  saveWeight,
  scoreAttributes,
  type ExportRow,
} from '../../../../../shared/review';
import type { PhotoWithScore } from '../../types/photo';
import type { PhotoSelection } from '../../hooks/useSelection';
import { copyFavorites } from '../../services/sidecar';
import { ScoreViewer } from '../ScoreViewer';
import { PhotoCard } from './PhotoCard';

interface PhotoGridProps {
  photos: PhotoWithScore[];
  directory: string;
  selection: PhotoSelection;
  onScorePhoto: (imageId: string) => void;
  busy: boolean;
  blocked: boolean;
  error: string | null;
}

type Sort = 'filename' | 'score' | 'score_desc';
const names = new Intl.Collator(undefined, { numeric: true });

function weighted(photo: PhotoWithScore, mix: number): PhotoWithScore {
  if (!photo.score || mix === 60) return photo;
  const { aesthetic, technical, total } = scoreAttributes(photo.score.attributes, mix);
  return {
    ...photo,
    score: {
      ...photo.score,
      aesthetic_score: aesthetic,
      technical_score: technical,
      final_score: total,
    },
  };
}

function exportScored(photos: PhotoWithScore[], favorites: Set<string>) {
  const rows: ExportRow[] = [];
  for (const photo of photos) {
    const result = photo.score;
    if (!result) continue;
    rows.push({
      photo: {
        name: photo.relative_path.replaceAll('\\', '/'),
        favorite: favorites.has(photo.image_id),
      },
      total: result.final_score,
      technical: result.technical_score,
      aesthetic: result.aesthetic_score,
      review: {
        source: result.attributes.model_name ?? 'Desktop',
        attributes: result.attributes,
        critique: result.explanation,
        tip: result.improvements.join(' '),
      },
    });
  }
  exportCsv(rows);
}

export function PhotoGrid({
  photos,
  directory,
  selection,
  onScorePhoto,
  busy,
  blocked,
  error,
}: PhotoGridProps) {
  const [sort, setSort] = useState<Sort>('score_desc');
  const { filter, setFilter, filtered, picks, favorites, toggle, warning } = selection;
  const [message, setMessage] = useState('');
  const [copying, setCopying] = useState(false);
  async function copy() {
    const destination = await window.electron.dialog.openDirectory(true);
    if (!destination) return;
    setCopying(true);
    try {
      const count = await copyFavorites(directory, destination, picks);
      setMessage('Copied ' + count + (count === 1 ? ' photo' : ' photos') + ' to ' + destination);
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : 'Could not copy favorites.');
    } finally {
      setCopying(false);
    }
  }
  const [selected, select] = useState('');
  const [mix, setMix] = useState(() => loadWeight() ?? 60);
  const [settings, setSettings] = useState(false);
  function adjust(value: number) {
    setMix(value);
    try {
      saveWeight(value === 60 ? null : value);
    } catch {
      setMessage('Your weight setting will last until reload.');
    }
  }
  const visible = useMemo(
    () =>
      filtered
        .map((photo) => weighted(photo, mix))
        .sort((a, b) => {
          if (sort !== 'filename') {
            if (!a.score && b.score) return 1;
            if (!b.score && a.score) return -1;
            if (a.score && b.score) {
              const delta = a.score.final_score - b.score.final_score;
              if (delta) return sort === 'score' ? delta : -delta;
            }
          }
          return names.compare(a.relative_path, b.relative_path);
        }),
    [filtered, sort, mix],
  );
  const index = visible.findIndex((photo) => photo.file_path === selected);
  // Keep the detail view open when a newly scored photo leaves the unscored filter.
  const original =
    index < 0 && selected ? photos.find((photo) => photo.file_path === selected) : null;
  const current = visible[index] ?? (original && weighted(original, mix));
  function move(delta: number) {
    if (visible.length)
      select(
        visible[
          index < 0
            ? delta > 0
              ? 0
              : visible.length - 1
            : (index + delta + visible.length) % visible.length
        ].file_path,
      );
  }
  return (
    <div className="flex-1 flex flex-col min-h-0">
      <div className="flex items-center flex-wrap gap-5 px-6 pb-5 pt-4 text-sm text-gray-400">
        <span className="mr-auto">
          {visible.length} {visible.length === 1 ? 'photo' : 'photos'}
        </span>
        {picks.length > 0 && (
          <button
            className="inline-flex items-center gap-2 text-violet-300 hover:text-white"
            disabled={copying}
            onClick={copy}
          >
            <FolderHeart size={16} />{' '}
            {copying ? 'Copying…' : 'Copy favorites (' + picks.length + ')'}
          </button>
        )}
        <button
          className="inline-flex items-center gap-2 hover:text-white"
          aria-expanded={settings}
          onClick={() => setSettings(!settings)}
        >
          <SlidersHorizontal size={16} />
          Weights {mix === 60 ? '' : mix + '/' + (100 - mix)}
        </button>
        <button
          className="inline-flex items-center gap-2 hover:text-white"
          disabled={busy || !visible.some((photo) => photo.score)}
          onClick={() => exportScored(visible, favorites)}
          title="Export visible scores to CSV"
        >
          <Download size={16} />
          Export
        </button>
        <label className="flex items-center gap-2">
          <ListFilter size={16} />
          <select
            aria-label="Filter photos"
            value={filter}
            onChange={(event) => setFilter(event.target.value as PhotoSelection['filter'])}
          >
            <option value="all">All photos</option>
            <option value="favorites">Favorites ({picks.length})</option>
            <option value="scored">Scored only</option>
            <option value="unscored">Unscored only</option>
          </select>
        </label>
        <label className="flex items-center gap-2">
          <ArrowDownWideNarrow size={16} />
          <select
            aria-label="Sort photos"
            value={sort}
            onChange={(event) => setSort(event.target.value as Sort)}
          >
            <option value="score_desc">Highest score</option>
            <option value="score">Lowest score</option>
            <option value="filename">File name</option>
          </select>
        </label>
      </div>
      {(message || warning) && (
        <div
          role="status"
          className="flex items-center justify-between gap-3 text-sm text-gray-300 mx-6 mb-4 break-all"
        >
          {message || warning}
          {message && (
            <button className="tool" aria-label="Dismiss" onClick={() => setMessage('')}>
              <X size={15} />
            </button>
          )}
        </div>
      )}
      {settings && (
        <div className="flex items-center gap-5 px-6 pb-5 text-sm text-gray-300">
          <span className="text-violet-300">Aesthetic {mix}%</span>
          <input
            aria-label="Aesthetic weight"
            className="flex-1 accent-violet-300"
            value={mix}
            type="range"
            min="0"
            max="100"
            onChange={(event) => adjust(Number(event.target.value))}
          />
          <span className="text-teal-300">Technical {100 - mix}%</span>
          <button onClick={() => adjust(60)} className="hover:text-white underline">
            Reset
          </button>
        </div>
      )}
      <div className="flex-1 overflow-y-auto pt-1 px-6 pb-6">
        {visible.length === 0 ? (
          <p className="text-center text-gray-400 p-10">No photos match this filter.</p>
        ) : (
          <div className="grid gap-x-4 gap-y-6 grid-cols-[repeat(auto-fill,minmax(210px,1fr))]">
            {visible.map((photo) => (
              <PhotoCard
                key={photo.file_path}
                photo={photo}
                favorite={favorites.has(photo.image_id)}
                toggle={() => toggle(photo.image_id)}
                onScore={() => onScorePhoto(photo.image_id)}
                onSelect={() => select(photo.file_path)}
                busy={busy || blocked}
              />
            ))}
          </div>
        )}
      </div>
      {current && (
        <ScoreViewer
          photo={current}
          favorite={favorites.has(current.image_id)}
          toggle={() => toggle(current.image_id)}
          onScore={() => onScorePhoto(current.image_id)}
          busy={busy || blocked}
          error={error}
          index={index}
          count={visible.length}
          move={move}
          onClose={() => select('')}
        />
      )}
    </div>
  );
}
