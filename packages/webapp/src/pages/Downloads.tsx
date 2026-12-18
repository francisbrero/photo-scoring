import { useState, useEffect } from 'react';
import { Download, ExternalLink, Monitor } from 'lucide-react';

interface ReleaseAsset {
  name: string;
  browser_download_url: string;
  size: number;
}
interface Release {
  tag_name: string;
  body?: string;
  assets: ReleaseAsset[];
}

const repository = 'francisbrero/photo-scoring';
const project = 'https://github.com/' + repository;
const installer = /\.(dmg|exe|appimage)$/i;
const systems: Record<string, string> = { dmg: 'macOS', exe: 'Windows', appimage: 'Linux' };

function platform(name: string) {
  const os = systems[name.split('.').pop()!.toLowerCase()];
  const arch = name.match(/(?:arm64|aarch64|x64|x86_64|universal)/i)?.[0];
  return arch ? os + ' · ' + arch : os;
}

export function Downloads() {
  const [release, setRelease] = useState<Release>();
  const [notice, setNotice] = useState('Checking for published installers…');

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    async function load() {
      try {
        const response = await fetch(
          'https://api.github.com/repos/' + repository + '/releases/latest',
          { signal },
        );
        if (response.status === 404) {
          if (!signal.aborted) setNotice('No public desktop release is available yet.');
          return;
        }
        if (!response.ok) throw Error();
        const data: Release = await response.json();
        const assets = data.assets.filter(
          (a) =>
            installer.test(a.name) &&
            a.browser_download_url.startsWith(project + '/releases/download/'),
        );
        if (!signal.aborted) {
          setRelease({ ...data, assets });
          setNotice(assets.length ? '' : 'The latest release has no desktop installers.');
        }
      } catch {
        if (!signal.aborted)
          setNotice('Could not check for installers. You can also browse releases on GitHub.');
      }
    }
    void load();
    return () => controller.abort();
  }, []);

  return (
    <div className="mx-auto max-w-3xl py-10">
      <Monitor size={34} className="mb-6 text-[var(--cloud-accent)]" />
      <h1 className="text-4xl font-semibold tracking-tight">PhotoScore desktop</h1>
      <p className="mt-5 text-lg leading-relaxed text-[var(--text-secondary)]">
        Rank a folder on your computer, mark favorites and copy full-resolution originals into a
        shortlist. Local estimates work offline. Optional cloud reviews send previews for analysis
        and can incur charges.
      </p>
      <div className="my-8 rounded-xl border border-[var(--border-color)] bg-[var(--bg-secondary)] p-6">
        <h2 className="mb-3 text-xl font-semibold">Installers {release?.tag_name}</h2>
        {notice && (
          <p role="status" className="text-[var(--text-secondary)]">
            {notice}
          </p>
        )}
        {release?.assets.map((asset) => (
          <a
            key={asset.name}
            className="flex items-center justify-between gap-6 border-t border-[var(--border-color)] py-4 hover:text-[var(--cloud-accent)]"
            href={asset.browser_download_url}
          >
            <span>
              <span className="font-semibold">{platform(asset.name)}</span>
              <span className="mt-1 block break-all text-sm text-[var(--text-secondary)]">
                {asset.name} · {(asset.size / 1048576).toFixed(1)} MB
              </span>
            </span>
            <Download className="shrink-0" size={20} aria-hidden />
          </a>
        ))}
        {release?.body && (
          <details className="mt-4">
            <summary className="cursor-pointer">Release notes</summary>
            <p className="mt-3 whitespace-pre-wrap break-words text-sm text-[var(--text-secondary)]">
              {release.body}
            </p>
          </details>
        )}
        <a
          className="mt-5 inline-flex items-center gap-2 text-sm text-[var(--cloud-accent)]"
          href={project + '/releases'}
          target="_blank"
          rel="noopener noreferrer"
        >
          All releases <ExternalLink size={15} />
        </a>
      </div>
      <p className="leading-relaxed text-[var(--text-secondary)]">
        If there is no installer for your system, you can{' '}
        <a className="underline underline-offset-4" href={project + '/tree/HEAD/packages/desktop'}>
          build from source
        </a>{' '}
        or{' '}
        <a href="/" className="underline underline-offset-4">
          review photos in the browser
        </a>
        .
      </p>
    </div>
  );
}
