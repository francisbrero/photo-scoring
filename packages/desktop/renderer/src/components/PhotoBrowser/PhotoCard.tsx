import { useState } from 'react';
import { Heart, ImageOff, LoaderCircle } from 'lucide-react';
import type { PhotoWithScore } from '../../types/photo';

interface Props {
  photo: PhotoWithScore;
  onScore: () => void;
  onSelect: () => void;
  busy: boolean;
  favorite: boolean;
  toggle: () => void;
}

export function PhotoCard({ photo, onScore, onSelect, busy, favorite, toggle }: Props) {
  const [unreadable, setUnreadable] = useState(false);
  return (
    <div className="relative min-w-0 group">
      <button
        onClick={onSelect}
        title={photo.relative_path}
        className="w-full text-left flex flex-col gap-2 rounded-lg text-gray-300 hover:text-white"
      >
        <span className="aspect-[1.42] w-full rounded-lg overflow-hidden bg-gray-800 grid place-items-center relative group-hover:ring-2 group-hover:ring-violet-300">
          {unreadable ? (
            <span className="flex items-center gap-2 text-sm">
              <ImageOff size={16} />
              No preview
            </span>
          ) : (
            <img
              src={photo.thumbnail}
              alt=""
              className="absolute inset-0 w-full h-full object-cover"
              loading="lazy"
              onError={() => setUnreadable(true)}
            />
          )}
          {photo.score && (
            <data
              value={photo.score.final_score}
              className="absolute left-2.5 bottom-2.5 grid place-items-center bg-gray-950/85 backdrop-blur-md rounded-md text-[13px] px-2 py-1 text-white font-semibold tabular-nums"
            >
              {photo.score.final_score.toFixed(1)}
            </data>
          )}
          {photo.isScoring && (
            <span className="absolute inset-0 grid place-items-center bg-black/55 text-white">
              <LoaderCircle className="animate-spin" />
            </span>
          )}
        </span>
        <span className="block truncate max-w-full text-[13px] font-medium">{photo.filename}</span>
      </button>
      <button
        onClick={toggle}
        aria-label={'Favorite ' + photo.filename}
        aria-pressed={favorite}
        className={
          'absolute top-2.5 right-2.5 grid place-items-center rounded-lg w-8 h-8 bg-gray-950/75 hover:bg-gray-950 group-focus-within:opacity-100 group-hover:opacity-100 ' +
          (favorite ? 'text-violet-300' : 'text-white opacity-0')
        }
      >
        <Heart size={16} fill={favorite ? 'currentColor' : 'none'} />
      </button>
      {!photo.score && !photo.isScoring && !unreadable && !busy && (
        <button
          onClick={onScore}
          aria-label={'Score ' + photo.filename}
          className="control primary absolute right-2 bottom-10 opacity-0 group-focus-within:opacity-100 group-hover:opacity-100"
        >
          Score
        </button>
      )}
    </div>
  );
}
