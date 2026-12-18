import { CreditPlans } from '../components/CreditPlans';
import { Footer } from '../components/Footer';

export function Pricing() {
  return (
    <div className="flex min-h-[calc(100vh-80px)] flex-col">
      <section className="mx-auto w-full max-w-4xl flex-1 px-4 py-14">
        <h1 className="text-4xl font-semibold tracking-tight">Cloud credits</h1>
        <p className="my-6 max-w-2xl leading-relaxed text-[var(--text-secondary)]">
          New accounts start with five credits. Scoring a new photo in the cloud library uses one
          credit. Viewing an existing review is free. Batch triage is priced separately.
        </p>
        <CreditPlans />
        <p className="mt-10 max-w-2xl leading-relaxed text-[var(--text-secondary)]">
          You can rank photos locally in the{' '}
          <a href="/" className="underline underline-offset-4">
            private workspace
          </a>{' '}
          without signing in. If you choose AI review there, OpenRouter bills your own key directly.
        </p>
      </section>
      <Footer />
    </div>
  );
}
