import { useEffect, useRef, useState } from 'react';
import {
  Aperture,
  ChartNoAxesColumn,
  ChevronLeft,
  ChevronRight,
  FolderOpen,
  Heart,
  ImageOff,
  Sparkles,
  X,
} from 'lucide-react';
import type { PhotoWithScore, ScoreResult } from '../../types/photo';

interface ScoreViewerProps {
  photo: PhotoWithScore;
  onClose: () => void;
  onScore: () => void;
  move: (delta: number) => void;
  index: number;
  count: number;
  busy: boolean;
  favorite: boolean;
  toggle: () => void;
  error: string | null;
}

function Details({ score }: { score: ScoreResult }) {
  const attrs = score.attributes;
  const sections = [
    {
      label: 'Aesthetic',
      icon: Aperture,
      color: 'text-violet-300',
      score: score.aesthetic_score,
      values: [
        ['Composition', attrs.composition],
        ['Subject strength', attrs.subject_strength],
        ['Visual appeal', attrs.visual_appeal],
      ],
    },
    {
      label: 'Technical',
      icon: ChartNoAxesColumn,
      color: 'text-teal-300',
      score: score.technical_score,
      values: [
        ['Sharpness', attrs.sharpness],
        ['Exposure', attrs.exposure_balance],
        ['Noise control', attrs.noise_level],
      ],
    },
  ] as const;
  return (
    <>
      <div className="flex gap-5 items-center py-6">
        <div
          className="w-24 h-24 rounded-full p-1.5 shrink-0"
          style={{ background: 'conic-gradient(#bba4ff ' + score.final_score + '%,#36363f 0)' }}
        >
          <div className="h-full rounded-full bg-gray-800 grid place-content-center text-center font-semibold text-2xl tabular-nums">
            {score.final_score.toFixed(1)}
            <span className="text-gray-400 font-normal text-xs mt-1">/ 100</span>
          </div>
        </div>
        <div>
          <h3 className="font-semibold text-lg">Final Score</h3>
          <div className="text-sm text-gray-400 mt-1 break-words">
            {attrs.model_name === 'local/pillow'
              ? 'Local pixel estimate'
              : attrs.model_name?.startsWith('local/qwen')
                ? 'Local AI · Qwen3-VL 2B'
                : attrs.model_name}
          </div>
        </div>
      </div>
      {sections.map((section) => (
        <section key={section.label} className="py-6 border-t border-gray-700">
          <h3 className="flex items-center gap-2 text-base font-semibold mb-4">
            <section.icon size={17} className={section.color} />
            {section.label}
            <span className={'ml-auto ' + section.color}>{Math.round(section.score * 100)}</span>
          </h3>
          {section.values.map(([label, value]) => (
            <div
              key={label}
              className="flex items-center justify-between gap-3 text-[13px] text-gray-300 mt-3"
            >
              <span className="w-[116px]">{label}</span>
              <span className="bg-gray-700 flex-1 h-1 rounded-full">
                <span
                  className={'block rounded-full h-full bg-current ' + section.color}
                  style={{ width: value * 100 + '%' }}
                />
              </span>
              <span className="text-right font-medium text-white tabular-nums w-6">
                {Math.round(value * 100)}
              </span>
            </div>
          ))}
        </section>
      ))}
      <section className="pt-6 border-t border-gray-700 text-sm text-gray-300 leading-relaxed">
        <h3 className="flex items-center gap-2 text-base font-semibold text-white mb-3">
          <Sparkles size={17} className="text-violet-300" />
          {attrs.model_name === 'local/pillow' ? 'Local analysis' : 'Photo critique'}
        </h3>
        {score.description && attrs.model_name !== 'local/pillow' && (
          <p className="mb-3">{score.description}</p>
        )}
        <p className="whitespace-pre-line">{score.explanation}</p>
        {score.improvements.map((tip, i) => (
          <p key={i} className="rounded-lg bg-violet-300/10 px-4 py-3 mt-4">
            {tip}
          </p>
        ))}
      </section>
    </>
  );
}

export function ScoreViewer({
  photo,
  onClose,
  onScore,
  move,
  index,
  count,
  busy,
  favorite,
  toggle,
  error,
}: ScoreViewerProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [width, setWidth] = useState(355);
  const [failed, setFailed] = useState('');
  const full = new URL(photo.thumbnail);
  full.searchParams.set('size', '2200');
  useEffect(() => {
    const node = dialog.current!;
    node.showModal();
    return () => node.close();
  }, []);
  return (
    <dialog
      ref={dialog}
      onCancel={onClose}
      aria-label="Photo review"
      className="m-0 w-screen h-screen max-w-none max-h-none bg-gray-950 text-white"
      onKeyDown={(event) => {
        if (event.metaKey || event.ctrlKey || event.altKey) return;
        if (event.key.toLowerCase() === 'f' && !event.repeat) toggle();
        if (event.key === 'ArrowRight' || event.key === 'ArrowLeft') {
          event.preventDefault();
          move(event.key === 'ArrowRight' ? 1 : -1);
        }
      }}
    >
      <div className="flex h-full">
        <div className="flex flex-col flex-1 min-w-0 bg-black/30">
          <div className="titlebar h-12 shrink-0" />
          <div className="flex-1 min-h-0 flex items-center justify-center px-6">
            {failed === photo.file_path ? (
              <p className="text-gray-400 flex gap-2">
                <ImageOff />
                Could not open this photo.
              </p>
            ) : (
              <img
                key={photo.file_path}
                className="max-w-full max-h-full object-contain"
                src={full.href}
                alt={photo.filename}
                onError={() => setFailed(photo.file_path)}
              />
            )}
          </div>
          <div className="flex items-center gap-3 px-6 h-[72px] shrink-0 text-sm">
            <span className="truncate" title={photo.relative_path}>
              {photo.filename}
            </span>
            <button
              className="tool mr-auto"
              title="Show in folder"
              onClick={() => window.electron.shell.showItemInFolder(photo.file_path)}
            >
              <FolderOpen size={17} />
            </button>
            <button
              className="tool"
              title="Favorite (F)"
              aria-label="Favorite"
              aria-pressed={favorite}
              onClick={toggle}
            >
              <Heart
                size={18}
                className={favorite ? 'text-violet-300' : ''}
                fill={favorite ? 'currentColor' : 'none'}
              />
            </button>
            <button
              className="tool"
              aria-label="Previous photo"
              onClick={() => move(-1)}
              disabled={count < 2}
            >
              <ChevronLeft size={18} />
            </button>
            {index >= 0 && (
              <span className="text-gray-300 tabular-nums">
                {index + 1} / {count}
              </span>
            )}
            <button
              className="tool"
              aria-label="Next photo"
              onClick={() => move(1)}
              disabled={count < 2}
            >
              <ChevronRight size={18} />
            </button>
          </div>
        </div>
        <div
          className="w-1 shrink-0 cursor-col-resize hover:bg-violet-300 active:bg-violet-300 bg-gray-800"
          onPointerDown={(event) => event.currentTarget.setPointerCapture(event.pointerId)}
          onPointerMove={(event) => {
            if (event.currentTarget.hasPointerCapture(event.pointerId))
              setWidth(
                Math.min(
                  600,
                  window.innerWidth * 0.55,
                  Math.max(295, window.innerWidth - event.clientX),
                ),
              );
          }}
        />
        <aside style={{ width }} className="px-6 pt-5 pb-8 bg-gray-800 overflow-y-auto max-w-[55%]">
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-semibold">Analysis</h2>
            <button className="tool" aria-label="Close review" onClick={onClose}>
              <X size={20} />
            </button>
          </div>
          {photo.score ? (
            <Details score={photo.score} />
          ) : (
            <section className="pt-8 text-sm text-gray-300">
              {error && <p className="mb-5 text-rose-300">{error}</p>}
              <button className="control primary" onClick={onScore} disabled={busy}>
                {photo.isScoring ? 'Scoring…' : 'Score photo'}
              </button>
            </section>
          )}
        </aside>
      </div>
    </dialog>
  );
}
