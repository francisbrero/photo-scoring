import { ExternalLink, Mail } from 'lucide-react';
import { Link } from 'react-router-dom';
import { Footer } from '../components/Footer';

export function Contact() {
  const support = import.meta.env.VITE_SUPPORT_EMAIL?.trim();
  return (
    <div className="flex min-h-[calc(100vh-80px)] flex-col">
      <section className="mx-auto w-full max-w-2xl flex-1 py-14">
        <h1 className="text-4xl font-semibold tracking-tight">Help and feedback</h1>
        <p className="mt-6 leading-relaxed text-[var(--text-secondary)]">
          For help with uploads, credits or account data, contact the person who runs this
          PhotoScore installation.
          {support
            ? ' The link below opens your email app.'
            : ' This server has no support email configured.'}
        </p>
        {support && (
          <a
            className="mt-4 inline-flex items-center gap-2 font-medium text-[var(--cloud-accent)]"
            href={'mailto:' + support}
          >
            <Mail size={18} />
            {support}
          </a>
        )}
        <h2 className="mb-3 mt-10 text-xl font-semibold">Report a software problem</h2>
        <p className="leading-relaxed text-[var(--text-secondary)]">
          Include the steps that led to the problem, your operating system and the file format. Keep
          originals, photo locations, API keys, email addresses and payment details out of public
          reports.
        </p>
        <div className="mt-5 flex flex-wrap items-center gap-6">
          <a
            className="inline-flex items-center gap-2 rounded-lg bg-[#b6a0ff] px-4 py-2.5 font-semibold text-[#171124]"
            href="https://github.com/francisbrero/photo-scoring/issues"
            target="_blank"
            rel="noopener noreferrer"
          >
            Project issues <ExternalLink size={16} />
          </a>
          <Link to="/about" className="underline underline-offset-4">
            How PhotoScore works
          </Link>
        </div>
      </section>
      <Footer />
    </div>
  );
}
