import { Aperture, Images, ListChecks, Settings2 } from 'lucide-react';
import type { ReactNode } from 'react';
import { version } from '../../../../package.json';

interface LayoutProps {
  children: ReactNode;
  onSettingsClick: () => void;
  onTriageClick: () => void;
  onCheckPicksClick: () => void;
  savedOnly: boolean;
  toggleSavedOnly: () => void;
  busy: boolean;
}

export function Layout({
  children,
  onSettingsClick,
  onTriageClick,
  onCheckPicksClick,
  savedOnly,
  toggleSavedOnly,
  busy,
}: LayoutProps) {
  return (
    <div className="flex flex-col h-screen bg-gray-950">
      <header className="titlebar shrink-0 flex items-center justify-between border-b border-gray-700 h-[66px] pl-24 pr-6 bg-gray-800">
        <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight">
          <Aperture size={28} className="text-violet-300" /> Photo Scorer
          <span className="text-xs font-normal tracking-normal text-gray-400">v{version}</span>
        </h1>
        <div className="flex items-center gap-2 min-[900px]:gap-4">
          <button
            type="button"
            role="switch"
            aria-checked={savedOnly}
            className={`flex items-center gap-2 text-sm whitespace-nowrap py-2 hover:text-white ${
              savedOnly ? 'text-violet-200' : 'text-gray-300'
            }`}
            title="Use existing scores in the library and triage. Stop if a review is missing."
            disabled={busy}
            onClick={toggleSavedOnly}
          >
            <span className={`rounded-full w-7 p-0.5 ${savedOnly ? 'bg-violet-300' : 'bg-gray-600'}`}>
              <span
                className={`block w-3 h-3 rounded-full transition-transform ${
                  savedOnly ? 'translate-x-3 bg-gray-950' : 'bg-white'
                }`}
              />
            </span>
            Saved only
          </button>
          <button onClick={onTriageClick} className="control" title="Triage Photos" disabled={busy}>
            <Images size={17} />
            Triage
          </button>
          <button onClick={onCheckPicksClick} className="control" disabled={busy}>
            <ListChecks size={17} />
            Check my picks
          </button>
          <button className="tool" title="Settings" onClick={onSettingsClick}>
            <Settings2 size={20} />
          </button>
        </div>
      </header>
      <main className="flex-1 overflow-hidden">{children}</main>
    </div>
  );
}
