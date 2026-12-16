import { Aperture, ChartNoAxesColumn, Lightbulb, SlidersHorizontal, Sparkles } from 'lucide-react';
import { fields, labels, type Ranked } from './scoring';

interface Props {
  item: Ranked;
  rank: number;
  count: number;
  settings: () => void;
  ai: () => void;
  busy: boolean;
}

export function Analysis({ item, rank, count, settings, ai, busy }: Props) {
  const { total, aesthetic, technical, review, photo } = item;
  const rating =
    total >= 90
      ? 'Excellent'
      : total >= 80
        ? 'Very good'
        : total >= 70
          ? 'Good'
          : total >= 50
            ? 'Fair'
            : 'Needs review';
  return (
    <aside className="analysis" aria-label="Score breakdown">
      <div className="line">
        <h2>Analysis</h2>
        <button
          className="icon"
          aria-label="Adjust scoring weights"
          title="Adjust scoring weights"
          onClick={settings}
        >
          <SlidersHorizontal />
        </button>
      </div>
      <div className="summary">
        <div className="dial">
          <svg viewBox="0 0 100 100" aria-hidden="true">
            <circle cx="50" cy="50" r="46" />
            <circle cx="50" cy="50" r="46" pathLength="100" strokeDasharray={total + ' 100'} />
          </svg>
          <strong>{Math.round(total)}</strong>
          <small>/ 100</small>
        </div>
        <div>
          <h3>{rating}</h3>
          <span>
            Ranked <b>#{rank}</b> of {count}
          </span>
        </div>
      </div>
      {[aesthetic, technical].map((value, index) => (
        <section key={index} className={index ? 'technical' : 'aesthetic'}>
          <h4>
            {index ? <ChartNoAxesColumn /> : <Aperture />}
            {index ? 'Technical' : 'Aesthetic'}
            <b>{Math.round(value * 100)}</b>
          </h4>
          {fields.slice(index * 3, index * 3 + 3).map((field, i) => {
            const n = Math.round(review.attributes[field] * 100);
            return (
              <div key={field} className="attribute">
                {labels[index * 3 + i]}
                <span className="track">
                  <span style={{ width: n + '%' }} />
                </span>
                <b>{n}</b>
              </div>
            );
          })}
        </section>
      ))}
      <section className="notes">
        <h4>
          <Sparkles />
          {photo.ai
            ? 'AI critique'
            : photo.sample
              ? 'Photo critique'
              : photo.csv
                ? 'Saved review'
                : 'Local analysis'}
        </h4>
        <p>{review.critique}</p>
        {review.tip && (
          <div className="tip">
            <Lightbulb />
            <p>{review.tip}</p>
          </div>
        )}
        {photo.ai && <small>Gemini 3.1 Flash Lite · OpenRouter</small>}
        {!photo.sample && !photo.csv && !photo.ai && (
          <button className="action" disabled={busy} onClick={ai}>
            <Sparkles />
            Get AI critique
          </button>
        )}
      </section>
    </aside>
  );
}
