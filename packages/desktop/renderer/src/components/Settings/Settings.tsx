import { useEffect, useRef, useState } from 'react';
import { Cloud, KeyRound, X } from 'lucide-react';
import { LocalModel } from '../LocalModel';
import { SelectionReport } from '../Triage/SelectionReport';
import type { LocalModels } from '../../hooks/useLocalAI';
import {
  getAuthStatus,
  login,
  signup,
  logout,
  type AuthStatus,
  getApiKeyStatus,
  setApiKey,
  deleteApiKey,
  type ApiKeyStatus,
} from '../../services/sidecar';

export function Settings({
  onClose,
  models,
  busy,
}: {
  onClose: () => void;
  models: LocalModels;
  busy: boolean;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [account, setAccount] = useState<AuthStatus | null>(null);
  const [key, setKey] = useState<ApiKeyStatus | null>(null);
  const [register, setRegister] = useState(false);
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');

  useEffect(() => {
    const node = dialog.current!;
    node.showModal();
    let active = true;
    getApiKeyStatus()
      .then((result) => {
        if (active) setKey(result);
      })
      .catch(() => {
        if (active) setError('Could not load key settings.');
      });
    getAuthStatus()
      .then((result) => {
        if (active) setAccount(result);
      })
      .catch(() => {
        if (active) setError('Could not check the account.');
      });
    return () => {
      active = false;
      node.close();
    };
  }, []);

  async function submit(action: () => Promise<string>) {
    setSaving(true);
    setError('');
    setMessage('');
    try {
      setMessage(await action());
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Unable to update settings.');
    } finally {
      setSaving(false);
    }
  }

  return (
    <dialog
      ref={dialog}
      onCancel={onClose}
      aria-label="Settings"
      className="m-auto rounded-2xl w-[650px] max-h-[90vh] overflow-y-auto bg-gray-800 text-white border border-gray-700 backdrop:bg-black/70 px-6 pb-6 text-sm"
    >
      <div className="sticky top-0 z-10 flex items-center justify-between bg-gray-800 py-4">
        <h2 className="font-semibold text-xl">Settings</h2>
        <button title="Close" className="tool" onClick={onClose}>
          <X size={20} />
        </button>
      </div>
      <section>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-base font-semibold">Local AI</h3>
          <SelectionReport />
        </div>
        <p className="mt-1 mb-3 text-gray-400">
          Install only the models you need. Your photos stay on this device.
        </p>
        <div className="divide-y divide-gray-700 rounded-xl border border-gray-700 bg-gray-900 px-4">
          {Object.values(models).map((setup) => (
            <LocalModel key={setup.model} setup={setup} settings busy={busy} />
          ))}
        </div>
      </section>
      <section className="border-t border-gray-700 pt-5 mt-5 space-y-3">
        <h3 className="text-base font-semibold flex gap-2 items-center">
          <Cloud size={18} className="text-violet-300" />
          Cloud account
        </h3>
        {!account ? (
          <p className="text-gray-400">Checking account…</p>
        ) : account.authenticated ? (
          <>
            <div className="flex gap-2 justify-between items-center">
              <div className="min-w-0">
                <p className="truncate">{account.user_email}</p>
                <p className="text-gray-400 mt-1">
                  {account.credits ?? 'Unknown'} credits available
                </p>
              </div>
              <button
                disabled={saving}
                className="control"
                onClick={() =>
                  submit(async () => {
                    const { message } = await logout();
                    setAccount({ authenticated: false, user_email: null, credits: null });
                    setRegister(false);
                    return message;
                  })
                }
              >
                Log out
              </button>
            </div>
            <a
              className="inline-block text-violet-300"
              href="https://photo-scoring.onrender.com/pricing"
              target="_blank"
              rel="noopener noreferrer"
            >
              Manage credits
            </a>
          </>
        ) : (
          <form
            className="space-y-3"
            onSubmit={(event) => {
              event.preventDefault();
              const data = new FormData(event.currentTarget);
              submit(async () => {
                const result = await (register ? signup : login)(
                  String(data.get('email')).trim(),
                  String(data.get('password')),
                );
                setAccount(result);
                if (!result.authenticated) setRegister(false);
                return result.message;
              });
            }}
          >
            <p className="text-gray-400 leading-relaxed">
              Cloud AI uses credits to review resized photos through OpenRouter.
            </p>
            <input
              required
              name="email"
              aria-label="Email"
              type="email"
              autoComplete="email"
              placeholder="Email address"
              className="preference"
            />
            <input
              required
              name="password"
              aria-label="Password"
              type="password"
              minLength={register ? 6 : undefined}
              autoComplete={register ? 'new-password' : 'current-password'}
              placeholder="Password"
              className="preference"
            />
            <div className="flex justify-between items-center">
              <button type="submit" className="control primary" disabled={saving}>
                {register ? 'Create account' : 'Log in'}
              </button>
              <button
                type="button"
                className="text-violet-300"
                disabled={saving}
                onClick={() => {
                  setRegister(!register);
                  setError('');
                }}
              >
                {register ? 'Use existing account' : 'Create account'}
              </button>
            </div>
          </form>
        )}
      </section>
      <section className="border-t border-gray-700 pt-5 mt-5 space-y-3">
        <h3 className="text-base font-semibold flex gap-2 items-center">
          <KeyRound size={17} className="text-violet-300" />
          OpenRouter key
        </h3>
        <p className="text-gray-400 leading-relaxed">
          Use your key for AI reviews and triage. Resized previews or contact sheets go to
          OpenRouter and use provider credits. The key stays in a local settings file.{' '}
          <a
            href="https://openrouter.ai/keys"
            target="_blank"
            rel="noopener noreferrer"
            className="text-violet-300"
          >
            Get a key
          </a>
        </p>
        {key &&
          (key.is_set && !editing ? (
            <div className="flex items-center gap-3">
              <span className="mr-auto font-mono">{key.masked_key}</span>
              <button className="control" disabled={saving} onClick={() => setEditing(true)}>
                Replace
              </button>
              <button
                className="text-rose-300"
                disabled={saving}
                onClick={() => {
                  if (confirm('Remove the saved OpenRouter key from this device?'))
                    submit(async () => {
                      await deleteApiKey();
                      setKey(await getApiKeyStatus());
                      return 'Saved key removed.';
                    });
                }}
              >
                Remove
              </button>
            </div>
          ) : (
            <form
              className="flex items-center gap-3"
              onSubmit={(event) => {
                event.preventDefault();
                const data = new FormData(event.currentTarget);
                submit(async () => {
                  await setApiKey(String(data.get('key')).trim());
                  setKey(await getApiKeyStatus());
                  setEditing(false);
                  return 'Key saved on this device.';
                });
              }}
            >
              <input
                aria-label="OpenRouter API key"
                type="password"
                name="key"
                className="preference min-w-0"
                required
                minLength={10}
                placeholder="OpenRouter API key"
                autoComplete="off"
              />
              <button className="control" disabled={saving}>
                Save
              </button>
              {editing && (
                <button type="button" className="text-gray-300" onClick={() => setEditing(false)}>
                  Cancel
                </button>
              )}
            </form>
          ))}
      </section>
      {error && (
        <p className="mt-4 text-rose-300" role="alert">
          {error}
        </p>
      )}
      {message && (
        <p className="mt-4 text-teal-300" role="status">
          {message}
        </p>
      )}
    </dialog>
  );
}
