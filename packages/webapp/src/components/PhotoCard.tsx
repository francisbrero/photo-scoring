import { useState } from 'react';
import { ImageOff, Lightbulb, SlidersHorizontal, Sparkles } from 'lucide-react';
import type { Photo, Correction } from '../types/photo';
import { ScoreBreakdown } from './ScoreBreakdown';
import { CorrectionForm } from './CorrectionForm';
import { Feedback } from './Feedback';
import { Expandable } from './Expandable';

interface PhotoCardProps {
  photo: Photo;
  correction?: Correction;
  onImageClick: (photo: Photo) => void;
  onCorrectionUpdate: (field: keyof Correction, value: string | number, photo: Photo) => void;
}

export function PhotoCard({ photo, correction, onImageClick, onCorrectionUpdate }: PhotoCardProps) {
  const [failedUrl, setFailedUrl] = useState<string | null>(null);
  return (
    <article className="min-w-0 overflow-hidden rounded-xl border border-[var(--border-color)] bg-[var(--bg-secondary)]">
      <button
        type="button"
        className="block aspect-[3/2] w-full cursor-pointer overflow-hidden bg-[var(--bg-tertiary)]"
        aria-label={'Review ' + (photo.original_filename || photo.image_path)}
        onClick={() => onImageClick(photo)}
      >
        {photo.image_url && failedUrl !== photo.image_url ? (
          <img
            src={photo.image_url}
            alt={photo.description ?? ''}
            onError={() => setFailedUrl(photo.image_url)}
            loading="lazy"
            className="h-full w-full object-cover transition-transform duration-300 hover:scale-[1.03]"
          />
        ) : (
          <span className="flex h-full flex-col items-center justify-center gap-3 text-[var(--text-muted)]">
            <ImageOff size={28} />
            Image unavailable
          </span>
        )}
      </button>
      <div className="px-5 pb-1">
        <div className="py-5">
          <ScoreBreakdown photo={photo} />
        </div>
        {photo.explanation && (
          <Expandable title="Critique" icon={Sparkles}>
            <Feedback text={photo.explanation} />
          </Expandable>
        )}
        {photo.improvements && (
          <Expandable title="How to improve" icon={Lightbulb}>
            <Feedback text={photo.improvements} />
          </Expandable>
        )}
        <Expandable
          title={correction ? 'Your assessment · Edited' : 'Your assessment'}
          icon={SlidersHorizontal}
        >
          <CorrectionForm photo={photo} correction={correction} onUpdate={onCorrectionUpdate} />
        </Expandable>
      </div>
    </article>
  );
}
