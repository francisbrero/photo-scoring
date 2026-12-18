import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import { apiFetch } from '../lib/api';

type Plan = { id: string; credits: number; price_cents: number; available: boolean };
const usd = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' });

export function CreditPlans({ checkout = false }: { checkout?: boolean }) {
  const { session } = useAuth();
  const [plans, setPlans] = useState<Plan[] | null>(null);
  const [pending, setPending] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    async function load() {
      try {
        const response = await apiFetch('/api/billing/plans', { signal });
        if (!response.ok) throw Error();
        const data = await response.json();
        if (!Array.isArray(data)) throw Error();
        if (!signal.aborted) setPlans(data.filter((plan) => plan.available));
      } catch {
        if (!signal.aborted) setError('Could not load credit plans. Please try again later.');
      }
    }
    void load();
    return () => controller.abort();
  }, []);

  async function purchase(plan: Plan) {
    if (!session || pending) return;
    setPending(plan.id);
    setError('');
    try {
      const response = await apiFetch('/api/billing/checkout', {
        method: 'POST',
        headers: {
          Authorization: 'Bearer ' + session.access_token,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          plan_id: plan.id,
          success_url: location.origin + '/settings?checkout=success',
          cancel_url: location.origin + '/settings?checkout=cancel',
        }),
      });
      const result = await response.json();
      if (!response.ok || !result.checkout_url)
        throw Error(typeof result.detail === 'string' ? result.detail : 'Could not open checkout.');
      const link = new URL(result.checkout_url);
      if (link.origin !== 'https://checkout.stripe.com')
        throw Error('Unexpected checkout destination.');
      window.location.assign(link.href);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Checkout failed.');
      setPending('');
    }
  }

  return (
    <>
      {error && (
        <p role="alert" className="mb-4 text-red-400">
          {error}
        </p>
      )}
      {!plans && !error && <p role="status">Loading credit plans…</p>}
      {plans?.length === 0 && (
        <p className="text-[var(--text-secondary)]">
          Credit purchases are disabled on this server. You can still use the{' '}
          <a href="/" className="underline underline-offset-4">
            private workspace
          </a>{' '}
          for free local estimates.
        </p>
      )}
      <div className="grid gap-4 md:grid-cols-3">
        {plans?.map((plan) => (
          <section
            key={plan.id}
            className="rounded-xl border border-[var(--border-color)] bg-[var(--bg-tertiary)] p-5"
          >
            <h3 className="font-medium">{plan.credits.toLocaleString('en-US')} credits</h3>
            <div className="mt-4 text-3xl font-semibold tabular-nums">
              {usd.format(plan.price_cents / 100)}
            </div>
            <p className="mt-1 mb-5 text-sm text-[var(--text-secondary)]">
              {(plan.price_cents / plan.credits).toFixed(2)}¢ per credit
            </p>
            {checkout ? (
              <button
                type="button"
                disabled={!!pending}
                onClick={() => purchase(plan)}
                className="w-full cursor-pointer rounded-lg bg-[#b6a0ff] px-4 py-2.5 font-semibold text-[#171124] hover:bg-[#c9b9ff] disabled:opacity-50"
              >
                {pending === plan.id ? 'Opening Stripe…' : 'Buy ' + plan.credits + ' credits'}
              </button>
            ) : (
              <Link
                className="font-medium underline underline-offset-4"
                to={session ? '/settings' : '/signup'}
              >
                {session ? 'Open billing' : 'Create account'}
              </Link>
            )}
          </section>
        ))}
      </div>
    </>
  );
}
