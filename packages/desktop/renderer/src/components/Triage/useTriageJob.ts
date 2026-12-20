import { useState, useEffect, useRef } from 'react';
import { clearReviewDraft, saveForReload, type ResumedTriage } from './session';
import {
  startTriage,
  getTriageStatus,
  getTriageResults,
  TriageConflict,
  cancelTriage,
  type TriageConfig,
  type TriageJob,
  type TriageStatus,
  type TriageResults,
} from '../../services/sidecar';

// Keep polling, cancellation and restoring an interrupted review in one place.
// The UI must never resubmit a job to recover an in-flight request.
export function useTriageJob(resumed: ResumedTriage | null, setError: (message: string) => void) {
  const [job, setJob] = useState<(TriageJob & { config: TriageConfig }) | null>(resumed?.job ?? null);
  const draft = resumed?.draft?.jobId === job?.job_id ? resumed?.draft : undefined;
  const [status, setStatus] = useState<TriageStatus | null>(null);
  const ending = useRef<'results' | 'cancel' | null>(null);
  const [results, setResults] = useState<TriageResults | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());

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
  }, [job, results, draft, setError]);

  async function startJob(config: TriageConfig) {
    ending.current = null;
    setStatus(null);
    const data = await startTriage(config);
    clearReviewDraft();
    setJob({ ...data, config });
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
    resetJob();
  }

  function toggle(id: string) {
    setSelected((previous) => {
      const next = new Set(previous);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function resetJob() {
    clearReviewDraft();
    setJob(null);
    setResults(null);
    setSelected(new Set());
    setStatus(null);
    ending.current = null;
  }

  return {
    processing: !!job && !results,
    savedOnly: job?.config.saved_only,
    status,
    results,
    selected,
    draft,
    startJob,
    cancel,
    toggle,
    resetJob,
  };
}
