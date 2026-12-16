import { lazy, Suspense } from 'react';
import Studio from './studio/Studio';
import { Home } from './pages/Home';

const CloudApp = lazy(() => import('./CloudApp'));
const Downloads = lazy(() =>
  import('./pages/Downloads').then(({ Downloads }) => ({ default: Downloads })),
);

export default function App() {
  // Keep the private workspace independent of Supabase initialization and auth.
  if (location.pathname === '/' && !location.hash.includes('access_token=')) return <Studio />;
  if (!import.meta.env.VITE_SUPABASE_URL || !import.meta.env.VITE_SUPABASE_ANON_KEY) {
    if (location.pathname === '/downloads') {
      return (
        <main className="min-h-screen bg-[var(--bg-primary)] px-5 py-5 text-[var(--text-primary)]">
          <a href="/" className="text-sm text-[var(--cloud-accent)]">
            ← Private workspace
          </a>
          <Suspense fallback={<p>Loading downloads…</p>}>
            <Downloads />
          </Suspense>
        </main>
      );
    }
    return <Home configured={false} />;
  }
  return (
    <Suspense fallback={<p>Loading account…</p>}>
      <CloudApp />
    </Suspense>
  );
}
