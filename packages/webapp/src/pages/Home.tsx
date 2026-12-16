type HomeProps = { configured: boolean; signedIn?: boolean; loading?: boolean };

export function Home({ configured, signedIn, loading }: HomeProps) {
  return (
    <main className="relative isolate flex min-h-[calc(100dvh-64px)] items-center overflow-hidden bg-black px-8 py-32 text-white">
      <img
        src="/samples/3.webp"
        alt=""
        className="absolute inset-0 -z-20 h-full w-full object-cover"
      />
      <div className="absolute inset-0 -z-10 bg-gradient-to-r from-black/90 via-black/60 to-black/20" />
      <div className="mx-auto w-full max-w-6xl">
        <h1 className="text-4xl font-semibold tracking-tight sm:text-6xl">Cloud library</h1>
        <p className="mt-6 max-w-lg text-lg leading-relaxed text-white/85">
          {configured
            ? 'Save originals to your Supabase account and review them across devices. Cloud analysis sends images to vision models through OpenRouter and uses account credits.'
            : 'This installation has no cloud account service configured. You can still import, rank and review photos in your browser.'}
        </p>
        <div className="mt-8 flex flex-wrap items-center gap-6">
          {configured && !loading && (
            <a
              href={signedIn ? '/dashboard' : '/login'}
              className="rounded-lg bg-[#b6a0ff] px-5 py-3 font-semibold text-[#171124] hover:bg-[#c9b9ff]"
            >
              {signedIn ? 'Open dashboard' : 'Sign in'}
            </a>
          )}
          <a href="/" className="underline underline-offset-4">
            Use private workspace
          </a>
        </div>
      </div>
    </main>
  );
}
