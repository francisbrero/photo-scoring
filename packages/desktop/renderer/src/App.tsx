import { useState, useEffect, useCallback, useRef } from 'react';
import {
  Cloud,
  Cpu,
  FolderOpen,
  Images,
  LoaderCircle,
  Monitor,
  RotateCw,
  Square,
} from 'lucide-react';
import welcomePhoto from '../../../webapp/public/samples/1.webp';
import { loadWeight } from '../../../shared/review';
import { Layout } from './components/Layout';
import { PhotoGrid } from './components/PhotoBrowser';
import { scoredLibrary } from './libraryScores';
import { FolderLibrary } from './components/FolderLibrary';
import { Settings } from './components/Settings';
import { LocalModel } from './components/LocalModel';
import { useLocalModels } from './hooks/useLocalAI';
import { TriageView } from './components/Triage/TriageView';
import { SelectionReport } from './components/Triage/SelectionReport';
import { clearReviewDraft, reconnectTriage, type ResumedTriage } from './components/Triage/session';
import { usePhotos } from './hooks/usePhotos';
import { useSelection } from './hooks/useSelection';
import {
  checkHealth,
  getAuthStatus,
  getApiKeyStatus,
  type AuthStatus,
  type Backend,
} from './services/sidecar';

function App() {
  const [savedOnly, setSavedOnly] = useState(() => localStorage.getItem('saved-only') === 'true');
  const [ready, setReady] = useState<boolean | null>(null);
  const [appleVision, setAppleVision] = useState(false);
  const [mix, setMix] = useState(() => loadWeight() ?? 60);
  const [panel, setPanel] = useState<'settings' | 'triage' | 'test' | null>(null);
  const [resumed, setResumed] = useState<ResumedTriage | null>(null);
  const [initialized, setInitialized] = useState(false);
  const [reconnecting, setReconnecting] = useState(false);
  const deferredDirectory = useRef<string | null>(null);
  const reviewing = panel === 'triage' || panel === 'test' || !!resumed;
  const [account, setAccount] = useState<AuthStatus | null>(null);
  const [hasKey, setHasKey] = useState<boolean | null>(null);
  const models = useLocalModels(ready === true);
  const setup = models.qwen;
  const localModels = Object.values(models);
  const {
    backend,
    changeBackend,
    photos,
    isLoading,
    error,
    currentDirectory,
    loadPhotos,
    scorePhoto,
    scoreAllPhotos,
    scoringAll,
    stopScoring,
    getLastDirectory,
    folderLibrary,
    removeFromLibrary,
  } = usePhotos(savedOnly);
  const selection = useSelection(photos, currentDirectory);

  useEffect(() => {
    let active = true;
    const update = () =>
      checkHealth().then((health) => {
        if (!active) return;
        if (health.ready) setAppleVision(health.appleVision);
        setReady(health.ready);
      });
    update();
    const timer = setInterval(update, ready ? 30000 : 2000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [ready]);

  // A local session does not need to look up an account, even if a login is saved.
  useEffect(() => {
    if (savedOnly || !ready || backend !== 'cloud' || panel || scoringAll) return;
    let active = true;
    getAuthStatus()
      .then((status) => {
        if (active) setAccount(status);
      })
      .catch(() => {
        if (active) setAccount(null);
      });
    return () => {
      active = false;
    };
  }, [ready, backend, panel, scoringAll, savedOnly]);

  useEffect(() => {
    if (savedOnly || !ready || backend !== 'openrouter' || panel) return;
    let active = true;
    getApiKeyStatus()
      .then((status) => {
        if (active) setHasKey(status.is_set);
      })
      .catch(() => {
        if (active) setHasKey(false);
      });
    return () => {
      active = false;
    };
  }, [ready, backend, panel, savedOnly]);

  const restore = useCallback(
    (review: ResumedTriage | null) => {
      // Loading the library can reveal cached scores and record a first look.
      // A resumed test must get its own results before that happens.
      setResumed(review);
      setInitialized(true);
      setReconnecting(false);
      const lastDir = getLastDirectory();
      if (review) {
        setPanel(null);
        deferredDirectory.current = lastDir;
      } else if (lastDir) {
        void loadPhotos(lastDir);
      }
    },
    [getLastDirectory, loadPhotos],
  );

  useEffect(() => {
    if (!ready || initialized) return;
    let active = true;
    let retry: ReturnType<typeof setTimeout>;
    function reconnect() {
      void reconnectTriage()
        .then((review) => {
          if (active) restore(review);
        })
        .catch(() => {
          if (!active) return;
          setReconnecting(true);
          retry = setTimeout(reconnect, 1000);
        });
    }
    reconnect();
    return () => {
      active = false;
      clearTimeout(retry);
    };
  }, [ready, initialized, restore]);

  const openFolder = useCallback(async () => {
    const directory = await window.electron.dialog.openDirectory();
    if (directory) loadPhotos(directory);
  }, [loadPhotos]);

  useEffect(() => {
    if (initialized && !reviewing) return window.electron.onOpenFolder(openFolder);
  }, [initialized, reviewing, openFolder]);
  useEffect(
    () =>
      window.electron.sidecar.onRestart(() => {
        // The restarted process has a new port. Refresh thumbnail links and
        // recover any scores the previous process finished writing.
        setReady(true);
        if (reviewing && currentDirectory) deferredDirectory.current = currentDirectory;
        else if (currentDirectory) void loadPhotos(currentDirectory);
      }),
    [currentDirectory, reviewing, loadPhotos],
  );

  const scoring = scoringAll || photos.some((p) => p.isScoring);
  const remaining = photos.filter((photo) => !photo.score).length;
  const reused = photos.filter((photo) => photo.score?.cached).length;
  const count = photos.length;
  const name = folderLibrary.find((folder) => folder.path === currentDirectory)?.name;
  const loggedOut = backend === 'cloud' && account && !account.authenticated;
  const blocked =
    savedOnly ||
    (backend === 'local' && !setup.available) ||
    (backend === 'cloud' && !account?.authenticated) ||
    (backend === 'openrouter' && !hasKey);
  const close = () => {
    if (reviewing) clearReviewDraft();
    setPanel(null);
    setResumed(null);
    if (deferredDirectory.current) {
      void loadPhotos(deferredDirectory.current);
      deferredDirectory.current = null;
    }
  };

  return (
    <Layout
      onSettingsClick={() => setPanel('settings')}
      onTriageClick={() => setPanel('triage')}
      onCheckPicksClick={() => setPanel('test')}
      savedOnly={savedOnly}
      toggleSavedOnly={() => {
        localStorage.setItem('saved-only', String(!savedOnly));
        setSavedOnly(!savedOnly);
      }}
      busy={scoring || isLoading || !ready || !initialized}
    >
      {!ready || !initialized ? (
        <div
          role="status"
          className="flex flex-col gap-3 items-center justify-center h-full text-gray-300"
        >
          <LoaderCircle className="text-violet-300 animate-spin" size={32} />
          {ready && reconnecting ? (
            <>
              Reconnecting to your previous review…
              <button
                className="control"
                onClick={() => {
                  clearReviewDraft();
                  restore(null);
                }}
              >
                Skip recovery and open library
              </button>
            </>
          ) : ready !== false ? (
            'Starting scoring engine…'
          ) : (
            'Waiting for the local scoring engine. If it stays offline, restart PhotoScore.'
          )}
        </div>
      ) : (
        <div className="flex h-full">
          <FolderLibrary
            folders={folderLibrary}
            currentPath={currentDirectory}
            onSelectFolder={loadPhotos}
            onRemoveFolder={removeFromLibrary}
            onAddFolder={openFolder}
          />
          <div className="flex-1 min-w-0 flex flex-col h-full">
            {error && (
              <div
                role="alert"
                className="break-all bg-rose-500/10 text-rose-200 px-6 py-3 text-sm"
              >
                {error}
              </div>
            )}
            {!count ? (
              isLoading ? (
                <div role="status" className="m-auto flex items-center gap-2 text-gray-300">
                  <LoaderCircle className="animate-spin" size={18} /> Reading photos…
                </div>
              ) : (
                <div className="flex flex-1 min-h-0 overflow-auto p-6">
                  <section className="max-w-[740px] w-full m-auto">
                    <img
                      src={welcomePhoto}
                      alt=""
                      className="w-full aspect-[2.4] max-h-[39vh] object-cover object-[50%_42%] rounded-2xl mb-7"
                    />
                    <h2 className="text-2xl font-semibold tracking-tight">
                      {currentDirectory
                        ? 'No photos to display'
                        : 'Find the photos you want to keep'}
                    </h2>
                    <p className="text-sm text-gray-400 mt-2 leading-6">
                      {currentDirectory
                        ? 'Try a folder with JPEG, PNG, HEIC, WebP or AVIF files.'
                        : 'Review a 30% shortlist or add a folder to see every photo. To test the ranking, choose “Check my picks” in the top bar before scoring.'}
                    </p>
                    <div className="flex flex-wrap gap-3 mt-5">
                      <button className="control primary" onClick={() => setPanel('triage')}>
                        <Images size={17} />
                        Create shortlist
                      </button>
                      <button className="control" onClick={openFolder}>
                        <FolderOpen size={18} />
                        Add folder
                      </button>
                    </div>
                    <div className="text-gray-400 mt-6 text-sm flex gap-2 items-center flex-wrap">
                      <Monitor size={16} />
                      {appleVision
                        ? 'Apple Vision works offline.'
                        : 'Local estimates work offline.'}
                      <button
                        className="text-violet-300 hover:underline"
                        onClick={() => setPanel('settings')}
                      >
                        {localModels.some((model) => model.status?.state === 'installing')
                          ? 'View AI download'
                          : localModels.some((model) => model.available)
                            ? 'Manage Local AI'
                            : 'Set up Local AI'}
                      </button>
                      <span className="mx-1 text-gray-500" aria-hidden="true">
                        ·
                      </span>
                      <SelectionReport />
                    </div>
                  </section>
                </div>
              )
            ) : (
              <>
                <div className="flex items-center flex-wrap px-6 pt-5 pb-2 gap-3">
                  <h2
                    className="text-xl font-semibold tracking-tight truncate max-w-[42%] mr-auto"
                    title={currentDirectory ?? undefined}
                  >
                    {name}
                  </h2>
                  <div className="text-sm text-gray-400 tabular-nums">
                    <span>{count - remaining}/{count} scored</span>
                    {reused > 0 && (
                      <span className="block text-xs text-violet-300" title="Loaded from saved reviews">
                        {reused} reused
                      </span>
                    )}
                  </div>
                  <label className="control">
                    {backend === 'local' ? (
                      <Cpu size={16} />
                    ) : backend === 'quick' ? (
                      <Monitor size={16} />
                    ) : (
                      <Cloud size={16} />
                    )}
                    <select
                      aria-label="Scoring mode"
                      value={backend}
                      disabled={scoring || isLoading}
                      onChange={(event) => changeBackend(event.target.value as Backend)}
                    >
                      <option value="quick">Local estimate</option>
                      <option value="local">Local AI · Qwen</option>
                      <option value="openrouter">OpenRouter key</option>
                      <option value="cloud">Cloud AI</option>
                    </select>
                  </label>
                  {scoringAll ? (
                    <button className="control" onClick={stopScoring} title="Stop after this photo">
                      <Square size={13} />
                      Stop
                    </button>
                  ) : (
                    !savedOnly && selection.pending.size > 0 && (
                      <button
                        className="control primary"
                        title="Only score photos missing a rating for this mode"
                        onClick={() => scoreAllPhotos(selection.pending)}
                        disabled={scoring || isLoading || blocked}
                      >
                        {selection.filter === 'favorites' ? 'Score favorites' : 'Score All'} (
                        {selection.pending.size})
                      </button>
                    )
                  )}
                  <button
                    className="tool"
                    title="Refresh folder"
                    disabled={scoring || isLoading}
                    onClick={() => currentDirectory && loadPhotos(currentDirectory)}
                  >
                    <RotateCw size={17} />
                  </button>
                </div>
                {savedOnly && !isLoading && (
                  <p className="px-6 py-2 text-sm text-violet-200">
                    Saved only is on.{' '}
                    {remaining
                      ? `${remaining} of ${count} missing in this mode. ` +
                        (remaining < count
                          ? 'Filter to “Scored only” to export existing ratings.'
                          : 'Choose a mode with saved scores.')
                      : 'All scores are available. Adjust weights or export without a new review.'}
                  </p>
                )}
                {!savedOnly && backend === 'local' && (
                  <div className="px-6 py-2">
                    <LocalModel setup={setup} />
                  </div>
                )}
                {!savedOnly && backend === 'cloud' && (
                  <div className="px-6 py-2 text-sm text-gray-300">
                    Resized previews go to OpenRouter via your account. Each new review uses one
                    credit.{' '}
                    {loggedOut ? (
                      <button
                        onClick={() => setPanel('settings')}
                        className="text-violet-300 underline"
                      >
                        Log in
                      </button>
                    ) : (
                      account?.credits != null && <span>{account.credits} available.</span>
                    )}
                  </div>
                )}
                {!savedOnly && backend === 'openrouter' && (
                  <div className="px-6 py-2 text-sm text-gray-300">
                    New reviews send resized photos to Gemini via OpenRouter. Provider charges
                    apply.{' '}
                    {hasKey === false && (
                      <button
                        onClick={() => setPanel('settings')}
                        className="text-violet-300 underline"
                      >
                        Add key
                      </button>
                    )}
                  </div>
                )}
                {isLoading && (
                  <p role="status" className="px-6 py-2 text-gray-400 text-sm">
                    Checking saved scores…
                  </p>
                )}
                <PhotoGrid
                  photos={photos}
                  savedOnly={savedOnly}
                  mix={mix}
                  setMix={setMix}
                  directory={currentDirectory!}
                  selection={selection}
                  onScorePhoto={scorePhoto}
                  busy={scoring || isLoading}
                  blocked={blocked}
                  error={error}
                />
              </>
            )}
          </div>
        </div>
      )}
      {panel === 'settings' && (
        <Settings onClose={close} models={models} busy={scoring} />
      )}
      {reviewing && (
        <TriageView
          requireSaved={savedOnly}
          resumed={resumed}
          startTest={panel === 'test'}
          appleVision={appleVision}
          models={models}
          initialMode={backend === 'local' && (panel !== 'test' || setup.available) ? 'local' : 'quick'}
          initialDirectory={currentDirectory}
          initialCount={new Set(photos.map((photo) => photo.image_id)).size}
          library={scoredLibrary(photos, backend, mix)}
          partiallyScored={remaining > 0 && remaining < count}
          onStarted={(config) => {
            if (config.directory !== currentDirectory || config.saved_only) return;
            // Secondary reviews also fill the library cache. Wait until the
            // dialog closes to show scores, even across several triage runs.
            const quick =
              config.mode === 'quick' ||
              config.include_builtins ||
              (config.mode === 'local' && config.criteria === 'quality');
            const qwen = config.mode === 'local' || config.include_qwen;
            if ((backend === 'quick' && quick) || (backend === 'local' && qwen)) {
              deferredDirectory.current = currentDirectory;
            }
          }}
          onReviewScores={(folder, mode) => {
            deferredDirectory.current = null;
            selection.setFilter('all');
            changeBackend(mode, folder);
          }}
          favorites={selection.favorites}
          addFavorites={selection.addFavorites}
          favoriteWarning={selection.warning}
          onClose={close}
        />
      )}
    </Layout>
  );
}
export default App;
