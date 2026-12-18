import type { Photo, Correction } from '../types/photo';

interface SliderRowProps {
  label: string;
  value: number;
  onChange: (value: number) => void;
}

function SliderRow({ label, value, onChange }: SliderRowProps) {
  return (
    <div className="flex gap-2.5 items-center mb-2">
      <label className="text-xs text-[var(--text-secondary)] w-20">{label}</label>
      <input
        type="range"
        aria-label={label}
        min="0"
        max="100"
        value={value}
        onChange={(e) => onChange(parseInt(e.target.value, 10))}
        className="min-w-0 flex-1 accent-[var(--cloud-accent)]"
      />
      <input
        type="number"
        aria-label={label + ' value'}
        min="0"
        max="100"
        value={value}
        onChange={(e) => onChange(Math.max(0, Math.min(100, parseInt(e.target.value, 10) || 0)))}
        className="w-14 bg-[var(--bg-primary)] border border-[var(--border-color)] text-[var(--text-primary)] p-1.5 rounded text-center text-sm"
      />
    </div>
  );
}

interface CorrectionFormProps {
  photo: Photo;
  correction?: Correction;
  onUpdate: (field: keyof Correction, value: string | number, photo: Photo) => void;
}

export function CorrectionForm({ photo, correction, onUpdate }: CorrectionFormProps) {
  const scoreValue = correction?.score ?? Math.round(photo.final_score ?? 0);
  const compositionValue = correction?.composition ?? Math.round((photo.composition || 0) * 100);
  const subjectValue = correction?.subject ?? Math.round((photo.subject_strength || 0) * 100);
  const appealValue = correction?.appeal ?? Math.round((photo.visual_appeal || 0) * 100);

  return (
    <div className="bg-[var(--bg-tertiary)] p-3 rounded-lg">
      <SliderRow
        label="Score (0-100)"
        value={scoreValue}
        onChange={(v) => onUpdate('score', v, photo)}
      />

      <SliderRow
        label="Composition"
        value={compositionValue}
        onChange={(v) => onUpdate('composition', v, photo)}
      />

      <SliderRow
        label="Subject"
        value={subjectValue}
        onChange={(v) => onUpdate('subject', v, photo)}
      />

      <SliderRow
        label="Appeal"
        value={appealValue}
        onChange={(v) => onUpdate('appeal', v, photo)}
      />

      <div className="flex gap-2.5 items-start mt-2">
        <label className="text-xs text-[var(--text-secondary)] w-20 pt-2">Notes</label>
        <textarea
          aria-label="Notes"
          placeholder="Why did you adjust the score?"
          value={correction?.notes || ''}
          onChange={(e) => onUpdate('notes', e.target.value, photo)}
          className="min-w-0 flex-1 bg-[var(--bg-primary)] border border-[var(--border-color)] text-[var(--text-primary)] p-2 rounded resize-y min-h-[60px] text-sm"
        />
      </div>
    </div>
  );
}
