import { Download, FileJson } from 'lucide-react';
import type { Photo } from '../types/photo';

interface ExportPanelProps {
  correctionsCount: number;
  onExportJSON: () => void;
  onExportCSV: (photos: Photo[]) => void;
  photos: Photo[];
}

export function ExportPanel({
  correctionsCount,
  onExportJSON,
  onExportCSV,
  photos,
}: ExportPanelProps) {
  const action =
    'flex cursor-pointer items-center justify-center gap-2 rounded-lg border border-[var(--border-color)] bg-[var(--bg-secondary)] px-3 py-2 hover:bg-[var(--bg-tertiary)]';
  return (
    <>
      {correctionsCount > 0 && (
        <button onClick={onExportJSON} className={action} aria-label="Export corrections as JSON">
          <FileJson size={16} /> Corrections
        </button>
      )}
      <button
        onClick={() => onExportCSV(photos)}
        className={action}
        aria-label="Export updated CSV"
      >
        <Download size={16} /> Export CSV
      </button>
    </>
  );
}
