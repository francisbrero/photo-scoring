import { useEffect, useRef, useState } from 'react';
import { ChartNoAxesColumn, X } from 'lucide-react';

export type ShortlistPreviews = 'ready' | 'pending' | 'failed' | 'empty';

interface Props {
  replay?: boolean;
  summary?: () => {
    primary: string;
    counts: string;
    curves: number[][];
    initial: {
      comparisonRate: number;
      hits: number;
      reviewed: number;
      shown: number;
      previews: ShortlistPreviews;
      changed: boolean;
    };
  };
}

export function SelectionReport({ summary, replay = false }: Props) {
  const [open, setOpen] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const frame = useRef<HTMLIFrameElement>(null);

  useEffect(() => {
    if (!open) return;
    const node = dialog.current!;
    const handleClose = (event: MessageEvent) => {
      if (event.data === 'close-selection-report' && event.source === frame.current?.contentWindow)
        setOpen(false);
    };
    node.showModal();
    window.addEventListener('message', handleClose);
    return () => {
      window.removeEventListener('message', handleClose);
      node.close();
    };
  }, [open]);

  return (
    <>
      <button
        type="button"
        className="inline-flex items-center gap-1.5 shrink-0 text-violet-300 hover:underline"
        onClick={() => setOpen(true)}
      >
        <ChartNoAxesColumn size={15} />
        {summary ? 'Explore results' : replay ? 'Replay 91 trips' : 'Selection benchmarks'}
      </button>
      {open && (
        <dialog
          aria-label="Offline selection report"
          ref={dialog}
          className="m-auto w-[96vw] max-w-[1300px] h-[94vh] rounded-2xl bg-gray-800 text-white backdrop:bg-black/70 overflow-hidden"
          onCancel={(event) => {
            event.preventDefault();
            event.stopPropagation();
            setOpen(false);
          }}
        >
          <div className="h-full flex flex-col">
            <div className="flex items-center justify-between text-sm px-5 py-2">
              <span>Selection report · Runs offline</span>
              <button
                type="button"
                className="tool"
                aria-label="Close report"
                onClick={() => setOpen(false)}
              >
                <X size={19} />
              </button>
            </div>
            <iframe
              ref={frame}
              className="w-full flex-1 border-0 bg-[#f7f7f2]"
              title="Selection results"
              sandbox="allow-scripts"
              src={replay ? './selection-report.html#history' : './selection-report.html'}
              onLoad={(event) => {
                // A sandboxed frame has an opaque origin. Pass only counts
                // and settings, never a photo, identifier, rank or path.
                if (summary) event.currentTarget.contentWindow?.postMessage(summary(), '*');
              }}
            />
          </div>
        </dialog>
      )}
    </>
  );
}
