import { useEffect, useRef, useState } from 'react';
import { apiFetch } from '../lib/api';
import { useAuth } from '../contexts/AuthContext';
import { uploadFilesToStorage, deleteUploadedFiles } from '../lib/storage';
import type {
  TriageConfig,
  TriageJob,
  TriageStatus,
  TriageResults,
  ActiveJobSummary,
} from '../types/triage';

export async function triageRequest(token: string, path: string, options: RequestInit = {}) {
  const response = await apiFetch('/api/triage/' + path, {
    ...options,
    headers: {
      Authorization: 'Bearer ' + token,
      ...(options.body && { 'Content-Type': 'application/json' }),
    },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const message =
      typeof body?.detail === 'string' ? body.detail : 'Triage failed. Please try again.';
    throw new TriageError(message, response.status);
  }
  return response;
}

class TriageError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

export function useTriage() {
  const { session, user, refreshCredits } = useAuth();
  const token = session?.access_token;
  const [recent, setRecent] = useState<ActiveJobSummary[]>([]);
  const [jobId, setJobId] = useState('');
  const [uploaded, setUploaded] = useState<number | null>(null);
  const [status, setStatus] = useState<TriageStatus | null>(null);
  const [results, setResults] = useState<TriageResults | null>(null);
  const [error, setError] = useState('');
  const upload = useRef<AbortController | null>(null);

  useEffect(() => () => upload.current?.abort(), []);

  useEffect(() => {
    if (!token || jobId || results) return;
    const controller = new AbortController();
    const { signal } = controller;
    triageRequest(token, 'active?include_completed=true', { signal })
      .then((response) => response.json())
      .then(({ jobs }) => {
        if (!signal.aborted) setRecent(jobs);
      })
      .catch(() => {
        if (!signal.aborted) setError('Could not load recent jobs.');
      });
    return () => controller.abort();
  }, [token, jobId, results]);

  // Poll after the previous response. Cancel stale work on reset or navigation.
  useEffect(() => {
    if (!token || !jobId || results) return;
    const controller = new AbortController();
    const { signal } = controller;
    let timer: ReturnType<typeof setTimeout>;
    let failures = 0;
    async function poll() {
      if (!token) return;
      try {
        const response = await triageRequest(token, jobId + '/status', { signal });
        const data: TriageStatus = await response.json();
        if (signal.aborted) return;
        setStatus(data);
        if (data.status === 'completed') {
          const response = await triageRequest(token, jobId + '/results', { signal });
          const selection: TriageResults = await response.json();
          if (!signal.aborted) setResults(selection);
          return;
        }
        if (data.status === 'failed' || data.status === 'cancelled') {
          setError(data.error_message || 'Triage did not finish.');
          setJobId('');
          void refreshCredits();
          return;
        }
        failures = 0;
      } catch (cause) {
        if (signal.aborted) return;
        if (++failures >= 3 || (cause instanceof TriageError && cause.status < 500)) {
          setError(cause instanceof Error ? cause.message : 'Could not load the shortlist.');
          setJobId('');
          return;
        }
      }
      timer = setTimeout(poll, 2000);
    }
    void poll();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [jobId, token, results, refreshCredits]);

  function open(id: string) {
    setResults(null);
    setError('');
    setStatus(null);
    setJobId(id);
  }

  async function start(files: File[], config: TriageConfig) {
    if (!token || !user || upload.current) return;
    const job_id = crypto.randomUUID();
    const controller = new AbortController();
    upload.current = controller;
    setError('');
    setUploaded(0);
    try {
      const manifest = await uploadFilesToStorage(
        files,
        user.id,
        job_id,
        setUploaded,
        controller.signal,
      );
      try {
        const response = await triageRequest(token, 'start-from-storage', {
          method: 'POST',
          body: JSON.stringify({ job_id, files: manifest, ...config }),
        });
        const job: TriageJob = await response.json();
        open(job.job_id);
      } catch (cause) {
        // A dropped response or duplicate ID may refer to a running, paid job.
        // Leave those originals intact and look up its status before retrying.
        if (cause instanceof TriageError && [400, 401, 402, 403, 422].includes(cause.status)) {
          await deleteUploadedFiles(manifest);
          throw cause;
        }
        open(job_id);
      }
      await refreshCredits();
    } catch (cause) {
      if (!controller.signal.aborted) {
        setError(cause instanceof Error ? cause.message : 'Could not start triage.');
      }
    } finally {
      upload.current = null;
      setUploaded(null);
    }
  }

  async function cancel() {
    if (!token || !jobId) return;
    try {
      await triageRequest(token, jobId, { method: 'DELETE' });
      open('');
      await refreshCredits();
    } catch {
      setError('Could not cancel this job. You can try again.');
    }
  }
  return { recent, jobId, uploaded, status, results, error, start, cancel, open };
}
