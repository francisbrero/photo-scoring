import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { CheckCircle2, LoaderCircle, X } from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { apiFetch } from '../lib/api';
import { CloudPhotoPicker } from '../components/CloudPhotoPicker';
import { useCloudFiles } from '../hooks/useCloudFiles';
import { PhotoImage } from '../studio/PhotoImage';

async function post(path: string, token: string, body?: FormData) {
  const response = await apiFetch(path, {
    method: 'POST',
    headers: { Authorization: 'Bearer ' + token },
    body,
  });
  const result = await response.json().catch(() => null);
  if (!response.ok || !result) {
    throw new Error(
      typeof result?.detail === 'string' ? result.detail : 'Request failed. Please try again.',
    );
  }
  return result;
}

export function Upload() {
  const { session, credits, refreshCredits } = useAuth();
  const selection = useCloudFiles();
  const { files, setFiles, preparing } = selection;
  const [uploading, setUploading] = useState(false);
  const stop = useRef(false);
  useEffect(
    () => () => {
      stop.current = true;
    },
    [],
  );

  const busy = Boolean(preparing) || uploading;
  const pending = files.filter((item) => item.status === 'pending' || item.status === 'failed');
  const completed = files.filter((item) => item.status === 'done').length;

  async function uploadAndScore() {
    if (!session || busy) return;
    setUploading(true);
    stop.current = false;
    try {
      // Only start the next paid review while the user is still on this page.
      for (const selected of pending) {
        if (stop.current) break;
        function update(status: (typeof files)[number]['status'], message?: string) {
          setFiles((previous) =>
            previous.map((item) => (item.id === selected.id ? { ...item, status, message } : item)),
          );
        }
        try {
          update('uploading', 'Uploading…');
          const body = new FormData();
          body.append('file', selected.file);
          const photo = await post('/api/photos/upload', session.access_token, body);
          if (!photo.id) throw Error('Upload did not return a photo ID.');
          if (photo.already_scored) {
            update('done', 'Already scored · no charge');
            continue;
          }
          update('scoring', 'Scoring…');
          const result = await post(
            '/api/photos/' + encodeURIComponent(photo.id) + '/score',
            session.access_token,
          );
          update('done', result.cached ? 'Already scored · no charge' : 'Scored');
        } catch (error) {
          update('failed', error instanceof Error ? error.message : 'Review failed');
        }
      }
    } finally {
      setUploading(false);
      await refreshCredits();
    }
  }

  return (
    <div className="max-w-4xl mx-auto">
      <h1 className="text-3xl font-semibold mb-3">Upload photos</h1>
      <p className="text-[var(--text-secondary)] mb-6">
        Originals are stored in your cloud account. AI review costs one credit per new photo. For
        private, on-device estimates,{' '}
        <a href="/" className="underline">
          use the local studio
        </a>
        .
      </p>
      <CloudPhotoPicker selection={selection} disabled={uploading} />
      {files.length > 0 && (
        <>
          <div className="mt-8 flex items-center justify-between gap-4">
            <h2 className="text-lg font-medium" aria-live="polite">
              {completed} of {files.length} reviewed
            </h2>
            <button
              disabled={busy}
              className="text-sm underline disabled:opacity-50"
              onClick={selection.clear}
            >
              Clear selection
            </button>
          </div>
          <ul className="my-4 divide-y divide-[var(--border-color)]">
            {files.map((item) => (
              <li key={item.id} className="flex items-center gap-4 py-3">
                <PhotoImage
                  src={item.thumb}
                  alt=""
                  className="h-14 w-20 shrink-0 rounded-md object-cover"
                />
                <div className="min-w-0 flex-1">
                  <p className="truncate">{item.file.name}</p>
                  <p
                    className={
                      'text-sm ' +
                      (item.status === 'failed' ? 'text-rose-400' : 'text-[var(--text-secondary)]')
                    }
                  >
                    {item.message}
                  </p>
                </div>
                {item.status === 'done' ? (
                  <CheckCircle2 className="text-emerald-500" aria-hidden />
                ) : item.status === 'uploading' || item.status === 'scoring' ? (
                  <LoaderCircle className="animate-spin" aria-hidden />
                ) : (
                  <button
                    disabled={busy}
                    aria-label={'Remove ' + item.file.name}
                    onClick={() => setFiles((previous) => previous.filter((f) => f.id !== item.id))}
                    className="p-2"
                  >
                    <X size={18} />
                  </button>
                )}
              </li>
            ))}
          </ul>
          <div className="flex items-center gap-4 flex-wrap">
            {pending.length > 0 && !uploading && (
              <button
                className="bg-violet-300 hover:bg-violet-200 text-gray-950 font-semibold rounded-lg px-5 py-3"
                onClick={uploadAndScore}
                disabled={busy}
              >
                Upload &amp; score {pending.length} {pending.length === 1 ? 'photo' : 'photos'}
              </button>
            )}
            {uploading && (
              <button
                onClick={() => {
                  stop.current = true;
                }}
                className="underline"
              >
                Stop after this photo
              </button>
            )}
            {completed > 0 && !uploading && (
              <Link className="font-medium underline" to="/dashboard">
                View results
              </Link>
            )}
            {credits !== null && (
              <p className="text-sm text-[var(--text-secondary)]">{credits} credits available</p>
            )}
          </div>
        </>
      )}
    </div>
  );
}
