import { useRef, useState } from 'react';
import { reviewExtras, type TriagePhoto, type TriageResults } from '../../services/sidecar';
import type { ReviewDraft } from './session';

export function useReviewExtras(all: TriageResults, draft?: ReviewDraft) {
  const [seenAll, setSeen] = useState(
    () => new Set([...(all.reviewed_extras ?? []), ...(draft?.seen ?? [])]),
  );
  const [moreAll, setMore] = useState<TriagePhoto[]>(() => {
    // Restore the exact tab on reload. On a new run keep previously opened
    // scored photos available, since the next batch skips these frames.
    const additional = new Set(draft?.more ?? all.reviewed_extras);
    return all.remaining_photos.filter((p) => additional.has(p.image_id));
  });
  const pending = useRef(false);
  const [counting, setCounting] = useState(false);
  const [countError, setCountError] = useState('');

  async function countExtras(photos: TriagePhoto[]) {
    if (pending.current) return false;
    const ids = photos.map((photo) => photo.image_id).filter((id) => !seenAll.has(id));
    setCountError('');
    if (!ids.length) return true;
    if (!all.primary_ranking) {
      setSeen((seen) => new Set([...seen, ...ids]));
      return true;
    }
    // A close or crash after showing these photos must not reset their cost.
    pending.current = true;
    setCounting(true);
    try {
      const confirmed = await reviewExtras(all.job_id, ids);
      setSeen((seen) => new Set([...seen, ...confirmed]));
      return true;
    } catch {
      setCountError('Could not save the review count. Try again or reopen this test.');
      return false;
    } finally {
      pending.current = false;
      setCounting(false);
    }
  }

  return { seenAll, moreAll, setMore, countExtras, counting, countError };
}
