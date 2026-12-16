import { activeTriage, type ActiveTriage } from '../../services/sidecar';

// Keep only the IDs needed across a window reload, scoped to this tab.
// Closing the window or quitting clears the draft. The engine owns the order.
const key = 'photoscore:shortlist:reload';

export interface ReviewDraft {
  jobId: string;
  checked: string[];
  seen: string[];
  more: string[];
  expanded: string;
}

export interface ResumedTriage {
  job: ActiveTriage;
  draft?: ReviewDraft;
}

export function saveForReload(draft: ReviewDraft | { jobId: string }) {
  try {
    sessionStorage.setItem(key, JSON.stringify(draft));
  } catch {
    // Storage can be disabled. Never interfere with closing the window.
  }
}

function takeDraft(): ReviewDraft | { jobId: string } | undefined {
  try {
    const data = JSON.parse(sessionStorage.getItem(key) ?? 'null');
    sessionStorage.removeItem(key);
    if (typeof data?.jobId !== 'string') return;
    if (Object.keys(data).length === 1) return { jobId: data.jobId };
    if (
      typeof data.expanded === 'string' &&
      [data.checked, data.seen, data.more].every(
        (ids) => Array.isArray(ids) && ids.every((id) => typeof id === 'string'),
      )
    )
      return data;
  } catch {
    // A malformed draft cannot reopen a delivered shortlist.
  }
}

export async function reconnectTriage(): Promise<ResumedTriage | null> {
  const draft = takeDraft();
  const job = await activeTriage(draft?.jobId);
  if (!job) return null;
  return { job, draft: draft?.jobId === job.job_id && 'checked' in draft ? draft : undefined };
}
