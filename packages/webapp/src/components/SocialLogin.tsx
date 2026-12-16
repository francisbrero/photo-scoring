import { useEffect, useState } from 'react';
import { useAuth } from '../contexts/AuthContext';

const labels = { google: 'Google', github: 'GitHub' };
type LoginProvider = keyof typeof labels;

export function SocialLogin({ onError }: { onError: (message: string | null) => void }) {
  const { signInWithProvider } = useAuth();
  const [enabled, setEnabled] = useState<LoginProvider[]>([]);
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    async function check() {
      try {
        const response = await fetch(
          import.meta.env.VITE_SUPABASE_URL.replace(/\/$/, '') + '/auth/v1/settings',
          {
            headers: { apikey: import.meta.env.VITE_SUPABASE_ANON_KEY },
            signal,
          },
        );
        if (!response.ok) return;
        const { external } = await response.json();
        if (!signal.aborted)
          setEnabled(
            (Object.keys(labels) as LoginProvider[]).filter((key) => external?.[key] === true),
          );
      } catch {
        // Email login still works when the provider list is unavailable.
      }
    }
    void check();
    return () => controller.abort();
  }, []);

  if (!enabled.length) return null;
  return (
    <div className="mb-6 space-y-3">
      {enabled.map((provider) => (
        <button
          key={provider}
          type="button"
          className="w-full cursor-pointer rounded-lg border border-[var(--border-color)] bg-[var(--bg-tertiary)] px-4 py-3 font-medium hover:opacity-80"
          onClick={async () => {
            onError(null);
            const { error } = await signInWithProvider(provider);
            if (error) onError(error.message);
          }}
        >
          Continue with {labels[provider]}
        </button>
      ))}
      <div className="text-center text-sm text-[var(--text-muted)]">or use email</div>
    </div>
  );
}
