import { useRef, useState } from 'react';
import { CloudUpload } from 'lucide-react';
import { types, type useCloudFiles } from '../hooks/useCloudFiles';

export function CloudPhotoPicker({
  selection,
  disabled = false,
}: {
  selection: ReturnType<typeof useCloudFiles>;
  disabled?: boolean;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const { preparing, errors, addFiles } = selection;
  const busy = Boolean(preparing) || disabled;
  return (
    <>
      <input
        ref={input}
        type="file"
        accept={types.join(',') + ',.heic,.heif'}
        multiple
        hidden
        onChange={(event) => {
          void addFiles(Array.from(event.target.files ?? []));
          event.target.value = '';
        }}
      />
      <button
        type="button"
        disabled={busy}
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(event) => {
          event.preventDefault();
          setDragging(false);
          if (!busy) void addFiles(Array.from(event.dataTransfer.files));
        }}
        onClick={() => input.current?.click()}
        className={
          'flex flex-col w-full items-center gap-2 p-10 rounded-xl border-2 border-dashed disabled:opacity-60 hover:border-violet-400 ' +
          (dragging ? 'bg-violet-500/10 border-violet-400' : 'border-[var(--border-color)]')
        }
      >
        <CloudUpload size={30} aria-hidden />
        <span className="font-medium break-all">
          {preparing ? 'Preparing ' + preparing : 'Drop photos here or choose files'}
        </span>
        <span className="text-sm text-[var(--text-secondary)]">
          JPEG, PNG, HEIC or WebP up to 50 MB each
        </span>
      </button>
      {errors.length > 0 && (
        <div role="status" className="mt-4 text-sm text-[var(--text-secondary)]">
          {errors.slice(0, 4).map((text, index) => (
            <p key={index}>{text}</p>
          ))}
          {errors.length > 4 && <p>{errors.length - 4} more files skipped</p>}
        </div>
      )}
    </>
  );
}
