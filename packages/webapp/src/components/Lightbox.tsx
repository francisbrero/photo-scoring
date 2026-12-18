import { useEffect, useRef, useState } from 'react';
import type { Photo } from '../types/photo';
import { isScored } from '../types/photo';
import { apiFetch } from '../lib/api';
import { useAuth } from '../contexts/AuthContext';
import { ChevronLeft, ChevronRight, RefreshCw, X } from 'lucide-react';
import { ScoreBreakdown } from './ScoreBreakdown';
import { Feedback } from './Feedback';

interface LightboxProps {
  photo: Photo;
  onClose: () => void;
  onPrev?: () => void;
  onNext?: () => void;
  hasPrev?: boolean;
  hasNext?: boolean;
  onPhotoUpdated?: (photo: Photo) => void;
}

export function Lightbox({
  photo,
  onClose,
  onPrev,
  onNext,
  hasPrev = false,
  hasNext = false,
  onPhotoUpdated,
}: LightboxProps) {
  const { session, refreshCredits } = useAuth();
  const [isReprocessing, setIsReprocessing] = useState(false);
  const [reprocessError, setReprocessError] = useState<string | null>(null);

  const handleReprocess = async () => {
    if (isReprocessing || !session?.access_token) return;

    setIsReprocessing(true);
    setReprocessError(null);

    try {
      const action = isScored(photo) ? 'regenerate' : 'score';
      const response = await apiFetch(`/api/photos/${photo.id}/${action}`, {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${session.access_token}`,
        },
      });

      if (!response.ok) {
        const error = await response.json();
        throw new Error(error.detail || 'Failed to reprocess');
      }

      if (action === 'score') void refreshCredits();
      const photoResponse = await apiFetch(`/api/photos/${photo.id}`, {
        headers: {
          Authorization: `Bearer ${session.access_token}`,
        },
      });

      if (!photoResponse.ok) throw new Error('Review saved. Reload the library to see it.');
      onPhotoUpdated?.(await photoResponse.json());
    } catch (err) {
      setReprocessError(err instanceof Error ? err.message : 'Failed to reprocess');
    } finally {
      setIsReprocessing(false);
    }
  };

  const dialog = useRef<HTMLDialogElement>(null);
  const [unavailable, setUnavailable] = useState<string | null>(null);
  useEffect(() => {
    const node = dialog.current!;
    const original = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    node.showModal();
    return () => {
      node.close();
      document.body.style.overflow = original;
    };
  }, []);

  const scored = isScored(photo);
  return (
    <dialog
      ref={dialog}
      aria-label={'Review ' + (photo.original_filename || photo.image_path)}
      className="m-auto max-h-[96dvh] w-[96vw] max-w-[1500px] overflow-y-auto rounded-xl border border-[var(--border-color)] bg-[var(--bg-secondary)] text-[var(--text-primary)] backdrop:bg-black/85"
      onCancel={onClose}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
      onKeyDown={(e) => {
        if (e.key === 'ArrowLeft' && hasPrev) onPrev?.();
        if (e.key === 'ArrowRight' && hasNext) onNext?.();
      }}
    >
      <div className="grid lg:grid-cols-[minmax(0,1fr)_380px]">
        <div className="relative flex min-h-60 items-center justify-center bg-[#0b0c0e] lg:h-[86dvh]">
          {photo.image_url && photo.image_url !== unavailable ? (
            <img
              className="max-h-[70dvh] w-full object-contain lg:max-h-full"
              src={photo.image_url}
              alt={photo.description || photo.image_path}
              onError={() => setUnavailable(photo.image_url)}
            />
          ) : (
            <p className="text-sm text-gray-300">Image unavailable</p>
          )}
          <div className="absolute inset-x-4 top-4 flex justify-between text-white">
            <div className="flex gap-2">
              {hasPrev && (
                <button
                  aria-label="Previous photo"
                  onClick={onPrev}
                  className="cursor-pointer rounded-lg bg-black/70 p-2 hover:bg-black"
                >
                  <ChevronLeft size={20} />
                </button>
              )}
              {hasNext && (
                <button
                  aria-label="Next photo"
                  onClick={onNext}
                  className="cursor-pointer rounded-lg bg-black/70 p-2 hover:bg-black"
                >
                  <ChevronRight size={20} />
                </button>
              )}
            </div>
            <button
              aria-label="Close"
              onClick={onClose}
              className="cursor-pointer rounded-lg bg-black/70 p-2 hover:bg-black"
            >
              <X size={20} />
            </button>
          </div>
        </div>
        <section className="space-y-6 p-6 text-sm leading-relaxed lg:max-h-[86dvh] lg:overflow-y-auto">
          <ScoreBreakdown photo={photo} detailed />
          {photo.explanation && (
            <div>
              <h3 className="mb-2 text-base font-semibold">Critique</h3>
              <Feedback text={photo.explanation} />
            </div>
          )}
          {photo.improvements && (
            <div className="rounded-lg bg-[var(--bg-tertiary)] p-4">
              <h3 className="mb-2 font-semibold">How to improve</h3>
              <Feedback text={photo.improvements} />
            </div>
          )}
          <button
            type="button"
            onClick={handleReprocess}
            disabled={isReprocessing}
            className="flex w-full cursor-pointer items-center justify-center gap-2 rounded-lg bg-[#b6a0ff] px-4 py-3 font-semibold text-[#171124] hover:bg-[#c9b9ff] disabled:opacity-60"
          >
            <RefreshCw size={16} className={isReprocessing ? 'animate-spin' : ''} />
            {isReprocessing
              ? 'Reviewing…'
              : scored
                ? 'Regenerate critique'
                : 'Analyze photo · 1 credit'}
          </button>
          {reprocessError && (
            <p role="alert" className="text-red-400">
              {reprocessError}
            </p>
          )}
          <p className="text-xs text-[var(--text-muted)]">Use ← and → to browse, Esc to close.</p>
        </section>
      </div>
    </dialog>
  );
}
