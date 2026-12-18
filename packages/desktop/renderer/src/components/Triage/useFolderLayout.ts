import { useEffect, useState } from 'react';
import { getFolderLayout, type FolderLayout } from '../../services/sidecar';
import { targetSize } from './target';

export function useFolderLayout(directory: string | null, target: string) {
  const [layout, setLayout] = useState<FolderLayout | null>(null);
  const [error, setError] = useState('');
  const [attempt, setAttempt] = useState(0);

  function refresh() {
    setLayout(null);
    setError('');
    setAttempt((n) => n + 1);
  }

  useEffect(() => {
    if (!directory) return;
    let active = true;
    getFolderLayout(directory)
      .then((data) => {
        if (active) setLayout(data);
      })
      .catch((reason) => {
        if (active)
          setError(reason instanceof Error ? reason.message : 'Could not check the folders.');
      });
    return () => {
      active = false;
    };
  }, [directory, attempt]);

  const folders = (layout?.folders ?? []).map(({ name, total }) => ({
    name,
    total,
    slots: targetSize(target, total, true),
  }));
  return {
    folders,
    refresh,
    error,
    id: layout?.layout_id,
    total: folders.reduce((sum, f) => sum + f.total, 0),
    slots: folders.reduce((sum, f) => sum + f.slots, 0),
  };
}
