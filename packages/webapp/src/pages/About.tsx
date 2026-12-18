import { useEffect } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { Footer } from '../components/Footer';

export function About() {
  const { hash } = useLocation();
  useEffect(() => {
    const section = document.getElementById(hash.slice(1));
    if (section) section.scrollIntoView();
    else window.scrollTo(0, 0);
  }, [hash]);

  return (
    <div className="min-h-[calc(100vh-80px)] flex flex-col">
      <div className="flex-1 py-16 px-4">
        <div className="max-w-4xl mx-auto">
          <h1 className="text-4xl font-semibold tracking-tight">About PhotoScore</h1>
          <p className="mt-5 text-lg leading-relaxed text-[var(--text-secondary)]">
            PhotoScore helps you shortlist a folder of photos. It combines composition, subject
            strength and visual appeal with sharpness, exposure and noise control. Use the ratings
            to guide a closer look at your originals.
          </p>
          <section className="my-9 space-y-4 leading-relaxed text-[var(--text-secondary)]">
            <h2 className="text-xl font-semibold text-[var(--text-primary)]">
              Choose how to review
            </h2>
            <p>
              In the{' '}
              <a href="/" className="underline underline-offset-4">
                private workspace
              </a>
              , imported photos get a local estimate. Adjusting the weights reuses the saved
              measurements. You can request a written AI review using your own OpenRouter key.
            </p>
            <p>
              The{' '}
              <Link to="/downloads" className="underline underline-offset-4">
                desktop app
              </Link>{' '}
              works directly with folders and can copy your favorite originals. The{' '}
              <Link to="/cloud" className="underline underline-offset-4">
                cloud library
              </Link>{' '}
              stores uploaded photos in your account for access across devices.
            </p>
          </section>

          {/* Terms of Service */}
          <section
            id="terms"
            className="scroll-mt-32 mb-16 bg-[var(--bg-secondary)] rounded-2xl p-8 border border-[var(--border-color)]"
          >
            <h2 className="text-2xl font-bold text-[var(--text-primary)] mb-6">Terms of Service</h2>

            <div className="space-y-6 text-[var(--text-secondary)]">
              <div>
                <h3 className="font-semibold text-[var(--text-primary)] mb-2">
                  1. Acceptance of Terms
                </h3>
                <p>
                  By accessing or using PhotoScorer, you agree to be bound by these Terms of
                  Service. If you do not agree to these terms, please do not use our service.
                </p>
              </div>

              <div>
                <h3 className="font-semibold text-[var(--text-primary)] mb-2">
                  2. Service Description
                </h3>
                <p>
                  PhotoScorer provides AI-powered photo analysis and scoring services. We analyze
                  uploaded photos to provide scores, feedback, and improvement suggestions. The
                  service is provided "as is" and we make no guarantees about the accuracy or
                  usefulness of the AI-generated feedback.
                </p>
              </div>

              <div>
                <h3 className="font-semibold text-[var(--text-primary)] mb-2">3. User Accounts</h3>
                <p>
                  You are responsible for maintaining the confidentiality of your account
                  credentials and for all activities that occur under your account. You must provide
                  accurate information when creating an account.
                </p>
              </div>

              <div>
                <h3 className="font-semibold text-[var(--text-primary)] mb-2">4. Photo Uploads</h3>
                <p>
                  You retain all rights to your photos. How your photo data is handled depends on
                  how you use the service.
                </p>
                <ul className="list-disc list-inside mt-2 space-y-1">
                  <li>
                    <strong>Private workspace and desktop local scoring</strong> use local image
                    measurements. Browser previews and scores are stored on this device. Optional AI
                    critique sends a resized preview through OpenRouter. Desktop Cloud AI sends the
                    resized preview to the API for OpenRouter review. AI grid triage sends contact
                    sheets for analysis.
                  </li>
                  <li>
                    <strong>Cloud uploads</strong> are sent to our cloud servers for processing and
                    stored to support your results. You can request deletion at any time.
                  </li>
                </ul>
                <p className="mt-2">
                  We do not share your photos with third parties except as necessary to provide the
                  service (e.g., AI processing via OpenRouter).
                </p>
              </div>

              <div>
                <h3 className="font-semibold text-[var(--text-primary)] mb-2">
                  5. Credits and Payments
                </h3>
                <p>
                  Credits are non-transferable and are used to analyze photos. Each photo analysis
                  consumes one credit. Purchased credits do not expire. Refunds for unused credits
                  may be requested within 30 days of purchase.
                </p>
              </div>

              <div>
                <h3 className="font-semibold text-[var(--text-primary)] mb-2">
                  6. Prohibited Content
                </h3>
                <p>
                  You may not upload photos that contain illegal content, violate others' rights, or
                  contain malware. We reserve the right to remove any content that violates these
                  terms and to terminate accounts that repeatedly violate our policies.
                </p>
              </div>

              <div>
                <h3
                  id="privacy"
                  className="scroll-mt-32 font-semibold text-[var(--text-primary)] mb-2"
                >
                  7. Privacy
                </h3>
                <p>
                  We collect and process personal data as described in our privacy practices. We use
                  industry-standard security measures to protect your data. Your photos are
                  processed securely and are not used to train AI models without your explicit
                  consent.
                </p>
                <p className="mt-2">
                  The private workspace stores previews in your browser. The desktop app reads local
                  originals. Cloud uploads are stored to support your results. You can request
                  deletion at any time.
                </p>
              </div>

              <div>
                <h3 className="font-semibold text-[var(--text-primary)] mb-2">
                  8. Limitation of Liability
                </h3>
                <p>
                  PhotoScorer is provided "as is" without warranties of any kind. We are not liable
                  for any damages arising from your use of the service, including but not limited to
                  loss of data, loss of profits, or any indirect damages.
                </p>
              </div>

              <div>
                <h3 className="font-semibold text-[var(--text-primary)] mb-2">
                  9. Changes to Terms
                </h3>
                <p>
                  We may update these terms from time to time. Continued use of the service after
                  changes constitutes acceptance of the new terms. We will notify users of
                  significant changes via email or through the service.
                </p>
              </div>

              <div>
                <h3 className="font-semibold text-[var(--text-primary)] mb-2">10. Contact</h3>
                <p>
                  For questions about these terms or our service, please{' '}
                  <Link to="/contact" className="text-[var(--cloud-accent)] hover:underline">
                    contact us
                  </Link>
                  .
                </p>
              </div>
            </div>

            <p className="text-sm text-[var(--text-muted)] mt-6">
              Original terms dated January 2025. Processing details updated December 2026.
            </p>
          </section>

          {/* CTA */}
          <div className="text-center">
            <Link
              to="/signup"
              className="inline-block px-8 py-4 bg-[#b6a0ff] text-[#171124] rounded-lg text-lg font-semibold hover:bg-[#c9b9ff] transition-colors"
            >
              Get Started Free
            </Link>
            <p className="text-[var(--text-muted)] mt-4">
              Start with 5 free credits. No credit card required.
            </p>
          </div>
        </div>
      </div>

      <Footer />
    </div>
  );
}
