import { useState } from 'react';
import { readThumbnail } from '../studio/analyze';

type Selection = {
  id: string;
  file: File;
  thumb: Blob;
  status: 'pending' | 'uploading' | 'scoring' | 'done' | 'failed';
  message?: string;
};

export const types = ['image/jpeg', 'image/png', 'image/heic', 'image/heif', 'image/webp'];

export function useCloudFiles(limit = Infinity) {
  const [files, setFiles] = useState<Selection[]>([]);
  const [errors, setErrors] = useState<string[]>([]);
  const [preparing, setPreparing] = useState('');

  function clear() {
    setFiles([]);
    setErrors([]);
  }

  async function addFiles(selection: File[]) {
    if (preparing) return;
    const seen = new Set(files.map((item) => item.id));
    const added: Selection[] = [];
    const skipped: string[] = [];
    for (const original of selection) {
      if (seen.size >= limit) {
        skipped.push('Choose up to ' + limit.toLocaleString() + ' photos at a time.');
        break;
      }
      setPreparing(original.name);
      try {
        // Some browsers supply only an extension for HEIC images.
        const file =
          !original.type && /\.hei[cf]$/i.test(original.name)
            ? new File([original], original.name, { type: 'image/heic' })
            : original;
        if (!types.includes(file.type)) throw Error('Unsupported file type');
        if (file.size > 50 * 1024 * 1024) throw Error('File exceeds 50 MB');
        const preview = await readThumbnail(file, seen);
        if (!preview) throw Error('Already selected');
        seen.add(preview.id);
        added.push({ id: preview.id, file, thumb: preview.thumb, status: 'pending' });
      } catch (error) {
        skipped.push(
          original.name + ' — ' + (error instanceof Error ? error.message : 'Unreadable image'),
        );
      }
    }
    setErrors(skipped);
    setFiles((previous) => [...previous, ...added]);
    setPreparing('');
  }

  return { files, setFiles, preparing, errors, addFiles, clear };
}
