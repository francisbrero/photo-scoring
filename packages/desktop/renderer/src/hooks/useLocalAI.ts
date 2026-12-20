import { useState, useCallback, useEffect, useRef } from 'react';
import {
  localAI,
  type LocalAction,
  type LocalModelId,
  type LocalStatus,
} from '../services/sidecar';

// Setup continues in the sidecar when the user closes Settings or changes modes.
function useLocalAI(ready: boolean, model: LocalModelId, name: string) {
  const [status, setStatus] = useState<LocalStatus | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const request = useRef(0);
  const changing = useRef(false);

  const update = useCallback(
    async (action: LocalAction = 'status') => {
      // A window focus check must never replace a setup or removal response.
      if (changing.current) return;
      const sequence = ++request.current;
      if (action !== 'status') {
        changing.current = true;
        setPending(true);
      }
      try {
        const current = await localAI(action, model);
        if (sequence !== request.current) return;
        setStatus(current);
        setError('');
      } catch (reason) {
        if (sequence !== request.current) return;
        if (action === 'status') {
          // A stale idle status hides the retry button. Active jobs keep polling.
          setStatus((current) =>
            current?.state === 'installing' || current?.in_use ? current : null,
          );
        }
        setError(reason instanceof Error ? reason.message : 'Local AI is unavailable.');
      } finally {
        if (sequence === request.current) {
          changing.current = false;
          setPending(false);
        }
      }
    },
    [model],
  );

  useEffect(() => {
    if (!ready) return;
    const refresh = () => void update();
    refresh();
    window.addEventListener('focus', refresh);
    const unsubscribe = window.electron.sidecar.onRestart(refresh);
    return () => {
      window.removeEventListener('focus', refresh);
      unsubscribe();
    };
  }, [ready, update]);

  useEffect(() => {
    if (!ready || pending || (status?.state !== 'installing' && !status?.in_use)) return;
    // Keep retrying even if successive network failures return the same error.
    let active = true;
    async function poll() {
      await update();
      if (active) timer = setTimeout(poll, 4000);
    }
    let timer = setTimeout(poll, error ? 4000 : 1000);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [ready, pending, status, error, update]);

  return {
    model,
    name,
    status,
    pending,
    error,
    update,
    available: status?.state === 'ready' && !pending,
  };
}

export type ModelSetup = ReturnType<typeof useLocalAI>;
export type LocalModels = Record<LocalModelId, ModelSetup>;

export function useLocalModels(ready: boolean): LocalModels {
  return {
    qwen: useLocalAI(ready, 'qwen', 'Local AI'),
    curator: useLocalAI(ready, 'curator', 'Curator'),
    siglip: useLocalAI(ready, 'siglip', 'SigLIP'),
    'qwen-vision': useLocalAI(ready, 'qwen-vision', 'Qwen Vision'),
    'scene-models': useLocalAI(ready, 'scene-models', 'Scene models'),
  };
}
