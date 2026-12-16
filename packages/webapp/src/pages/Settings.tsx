import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { RefreshCw } from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { CreditPlans } from '../components/CreditPlans';
import { apiFetch } from '../lib/api';

type Transaction = { id: string; amount: number; type: string; created_at: string };
const labels: Record<string, string> = {
  purchase: 'Credit purchase',
  inference: 'Analysis',
  usage: 'Analysis',
  trial: 'Welcome credits',
  refund: 'Credit refund',
};
const date = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });

export function Settings() {
  const { user } = useAuth();
  return user ? <Account key={user.id} /> : null;
}

function Account() {
  const { user, session, credits, refreshCredits } = useAuth();
  const [params, setParams] = useSearchParams();
  const [checkout] = useState(() => params.get('checkout'));
  const [version, setVersion] = useState(0);
  const [history, setHistory] = useState<{ rows?: Transaction[]; error?: string }>({});
  const token = session?.access_token;

  useEffect(() => {
    if (params.has('checkout')) setParams({}, { replace: true });
  }, [params, setParams]);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    async function load() {
      try {
        const response = await apiFetch('/api/billing/transactions?limit=10', {
          headers: { Authorization: 'Bearer ' + token },
          signal,
        });
        if (!response.ok) throw Error();
        const { transactions } = await response.json();
        if (!Array.isArray(transactions)) throw Error();
        if (!signal.aborted) setHistory({ rows: transactions });
      } catch {
        if (!signal.aborted)
          setHistory({ error: 'Could not load transaction history. Refresh to try again.' });
      }
    }
    if (token) void load();
    return () => controller.abort();
  }, [token, version]);

  return (
    <div className="mx-auto max-w-4xl space-y-8 py-8">
      <header>
        <h1 className="text-3xl font-semibold">Account settings</h1>
        <p className="mt-2 break-all text-[var(--text-secondary)]">{user?.email}</p>
      </header>
      {checkout === 'success' && (
        <p role="status">
          Back from checkout. Credits appear once Stripe confirms payment. Refresh to check the
          balance.
        </p>
      )}
      {checkout === 'cancel' && <p role="status">Checkout canceled.</p>}
      <section className="rounded-xl border border-[var(--border-color)] bg-[var(--bg-secondary)] p-6">
        <div className="mb-6 flex items-center justify-between gap-3">
          <div>
            <h2 className="text-sm text-[var(--text-secondary)]">Available credits</h2>
            <p className="mt-1 text-4xl font-semibold tabular-nums">{credits ?? '—'}</p>
          </div>
          <button
            type="button"
            className="flex cursor-pointer items-center gap-2 rounded-lg border border-[var(--border-color)] px-4 py-2"
            onClick={() => {
              void refreshCredits();
              setHistory({});
              setVersion((v) => v + 1);
            }}
          >
            <RefreshCw size={16} />
            Refresh
          </button>
        </div>
        <CreditPlans checkout />
      </section>
      <section>
        <h2 className="mb-3 text-xl font-semibold">Recent transactions</h2>
        {history.error ? (
          <p role="alert">{history.error}</p>
        ) : !history.rows ? (
          <p>Loading transactions…</p>
        ) : !history.rows.length ? (
          <p>No transactions yet.</p>
        ) : (
          <ul>
            {history.rows.map((transaction) => (
              <li
                className="flex items-center justify-between border-b border-[var(--border-color)] py-4"
                key={transaction.id}
              >
                <div>
                  <p>{labels[transaction.type] ?? transaction.type}</p>
                  <time
                    dateTime={transaction.created_at}
                    className="text-xs text-[var(--text-secondary)]"
                  >
                    {date.format(new Date(transaction.created_at))}
                  </time>
                </div>
                <span className="font-medium tabular-nums">
                  {transaction.amount > 0 ? '+' : ''}
                  {transaction.amount} {Math.abs(transaction.amount) === 1 ? 'credit' : 'credits'}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
