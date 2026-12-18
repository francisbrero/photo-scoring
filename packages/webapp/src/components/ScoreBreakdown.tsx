import { MapPin } from 'lucide-react';
import { fields, labels } from '../../../shared/review';
import { getColorPalette, getScoreLabel, isScored, type Photo } from '../types/photo';

function Metric({ label, value, technical }: { label: string; value: number; technical: boolean }) {
  const percentage = Math.round(value * 100);
  return (
    <div>
      <div className="mb-1.5 flex justify-between gap-1 text-xs text-[var(--text-secondary)]">
        {label}
        <span className="tabular-nums text-[var(--text-primary)]">{percentage}</span>
      </div>
      <div className="h-1 overflow-hidden rounded bg-[var(--bg-tertiary)]">
        <div
          className={'h-full rounded ' + (technical ? 'bg-[#72d6bb]' : 'bg-[#b6a0ff]')}
          style={{ width: percentage + '%' }}
        />
      </div>
    </div>
  );
}

export function ScoreBreakdown({ photo, detailed = false }: { photo: Photo; detailed?: boolean }) {
  const palette = getColorPalette(photo.features_json);
  const tags = [photo.scene_type, photo.lighting, photo.subject_position, palette].filter(Boolean);
  return (
    <div className="space-y-4">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <h2 className="break-all font-medium">{photo.original_filename || photo.image_path}</h2>
          <div className="mt-1 text-sm text-[var(--text-secondary)]">
            {getScoreLabel(photo.final_score)}
          </div>
        </div>
        {isScored(photo) && (
          <span className="text-3xl font-semibold tabular-nums">
            {photo.final_score!.toFixed(1)}
          </span>
        )}
      </div>
      {isScored(photo) && (
        <div className="grid grid-cols-2 gap-3">
          {photo.aesthetic_score != null && (
            <Metric label="Aesthetic" value={photo.aesthetic_score} technical={false} />
          )}
          {photo.technical_score != null && (
            <Metric label="Technical" value={photo.technical_score} technical />
          )}
          {detailed &&
            [0, 3, 1, 4, 2, 5].map((i) => {
              const value = photo[fields[i]];
              return value == null ? null : (
                <Metric key={fields[i]} label={labels[i]} value={value} technical={i >= 3} />
              );
            })}
        </div>
      )}
      {photo.description && (
        <p className="text-sm leading-relaxed text-[var(--text-secondary)]">{photo.description}</p>
      )}
      {tags.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {tags.map((tag, i) => (
            <span
              key={i}
              className="rounded-md bg-[var(--bg-tertiary)] px-2 py-1 text-xs text-[var(--text-secondary)]"
            >
              {tag}
            </span>
          ))}
        </div>
      )}
      {photo.location_name && (
        <p className="flex items-center gap-1.5 text-sm text-[var(--cloud-accent)]">
          <MapPin size={15} />
          {[photo.location_name, photo.location_country].filter(Boolean).join(', ')}
        </p>
      )}
      {(photo.qwen_aesthetic != null ||
        photo.gpt4o_aesthetic != null ||
        photo.gemini_aesthetic != null) && (
        <div className="flex gap-3 text-xs text-[var(--text-secondary)]">
          {photo.qwen_aesthetic != null && <span>Qwen {photo.qwen_aesthetic}</span>}
          {photo.gpt4o_aesthetic != null && <span>GPT {photo.gpt4o_aesthetic}</span>}
          {photo.gemini_aesthetic != null && <span>Gemini {photo.gemini_aesthetic}</span>}
        </div>
      )}
    </div>
  );
}
