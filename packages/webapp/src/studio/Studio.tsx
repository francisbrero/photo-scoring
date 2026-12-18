import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Aperture,
  ArrowDownWideNarrow,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Download,
  Heart,
  Image as Picture,
  Images,
  LayoutGrid,
  Maximize,
  Settings2,
  Trash2,
  Upload,
  X,
} from 'lucide-react';
import { ImportDialog, ReviewDialog, ScoringSettings } from './Dialogs';
import { Analysis } from './Analysis';
import { PhotoImage } from './PhotoImage';
import { Modal } from './Modal';
import { score, exportCsv, type Photo } from './scoring';
import { loadWeight, saveWeight } from '../../../shared/review';
import { useLibrary } from './useLibrary';
import { droppedFiles, type Source } from './importFiles';
import './studio.css';

type Panel = 'settings' | 'remove' | 'clear' | 'ai' | 'expanded' | 'import' | null;

export default function Studio() {
  const library = useLibrary();
  const { photos, demo, csvMode, busy, progress, message, setMessage } = library;
  const [mix, setMix] = useState<number | null>(() => (csvMode ? null : loadWeight()));
  const [grid, setGrid] = useState(false);
  const [favorites, setFavorites] = useState(false);
  const [selected, select] = useState('');
  const [sort, setSort] = useState('Highest score');
  const [panel, show] = useState<Panel>(null);
  const [dragging, drag] = useState(false);
  const files = useRef<HTMLInputElement>(null);
  const folder = useRef<HTMLInputElement>(null);
  const active = useRef<HTMLButtonElement>(null);
  const ranked = useMemo(
    () =>
      photos
        .map((p) => score(p, mix))
        .sort((a, b) => b.total - a.total || a.photo.name.localeCompare(b.photo.name)),
    [photos, mix],
  );
  const visible = useMemo(() => {
    const list = ranked.filter((x) => !favorites || x.photo.favorite);
    if (sort === 'Lowest score') list.reverse();
    if (sort === 'File name') {
      const byName = new Intl.Collator(undefined, { numeric: true });
      list.sort((a, b) => byName.compare(a.photo.name, b.photo.name));
    }
    return list;
  }, [ranked, favorites, sort]);
  const index = Math.max(
    0,
    visible.findIndex((x) => x.photo.id === selected),
  );
  const item = visible[index];
  const photo = item?.photo;
  const pending = visible.map((x) => x.photo).filter((p) => !p.ai && !p.sample);

  function move(delta: number) {
    if (visible.length) select(visible[(index + delta + visible.length) % visible.length].photo.id);
  }
  function toggle(p: Photo) {
    if (!busy) void library.update(p, { favorite: !p.favorite });
  }
  function close() {
    show(null);
  }
  function changeWeight(value: number | null) {
    if (photo) select(photo.id);
    setMix(value);
    if (!csvMode) {
      try {
        saveWeight(value);
      } catch {
        setMessage('Your weight setting will last until reload.');
      }
    }
  }
  function add(list: FileList | Source[] | null) {
    if (!list?.length || busy || csvMode) return;
    close();
    setFavorites(false);
    if (demo) select('');
    library.add(Array.from(list));
  }

  useEffect(() => {
    active.current?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  }, [photo?.id, grid, index]);

  useEffect(() => {
    function keyboard(e: KeyboardEvent) {
      if (
        !photo ||
        (panel && panel !== 'expanded') ||
        e.metaKey ||
        e.ctrlKey ||
        e.altKey ||
        (e.target instanceof HTMLElement && e.target.matches('input,select,textarea'))
      )
        return;
      if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
        e.preventDefault();
        move(e.key === 'ArrowRight' ? 1 : -1);
      }
      if (e.key.toLowerCase() === 'f' && !e.repeat && !(panel && favorites)) toggle(photo);
      if (e.key === 'Escape' && !panel) setGrid(false);
    }
    window.addEventListener('keydown', keyboard);
    return () => window.removeEventListener('keydown', keyboard);
  });

  useEffect(() => {
    if (!message || csvMode) return;
    const timeout = setTimeout(() => setMessage(''), 6500);
    return () => clearTimeout(timeout);
  }, [message, setMessage, csvMode]);

  const arrows = (
    <div className="arrows">
      <button
        className="icon"
        aria-label="Previous photo"
        onClick={() => move(-1)}
        disabled={visible.length < 2}
      >
        <ChevronLeft />
      </button>
      <span>
        {index + 1} <em>/</em> {visible.length}
      </span>
      <button
        className="icon"
        aria-label="Next photo"
        onClick={() => move(1)}
        disabled={visible.length < 2}
      >
        <ChevronRight />
      </button>
    </div>
  );
  const sortBy = (
    <label className="sort">
      <ArrowDownWideNarrow />
      {sort}
      <ChevronDown />
      <select aria-label="Sort photos" value={sort} onChange={(e) => setSort(e.target.value)}>
        <option>Highest score</option>
        <option>Lowest score</option>
        <option>File name</option>
      </select>
    </label>
  );
  const thumbnails = useMemo(
    () =>
      visible.map(({ photo: p, total }) => (
        <button
          key={p.id}
          ref={p === photo ? active : null}
          aria-current={p === photo}
          className="frame"
          aria-label={'View ' + p.name}
          onClick={() => {
            select(p.id);
            setGrid(false);
          }}
        >
          <PhotoImage src={p.thumb} alt="" loading={p.sample ? 'eager' : 'lazy'} />
          <strong>{Math.round(total)}</strong>
          {p.favorite && <Heart fill="currentColor" />}
        </button>
      )),
    [visible, photo],
  );

  return (
    <div
      className="studio"
      onDragOver={(e) => {
        e.preventDefault();
        if (!busy && !csvMode && e.dataTransfer.types.includes('Files')) drag(true);
      }}
      onDragLeave={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node)) drag(false);
      }}
      onDrop={(e) => {
        e.preventDefault();
        drag(false);
        add(droppedFiles(e.dataTransfer));
      }}
    >
      <input
        ref={files}
        type="file"
        accept="image/jpeg,image/png,image/webp,image/avif,.heic,.heif"
        multiple
        hidden
        onChange={(e) => {
          add(e.target.files);
          e.target.value = '';
        }}
      />
      <input
        ref={folder}
        type="file"
        {...{ webkitdirectory: '' }}
        multiple
        hidden
        onChange={(e) => {
          add(e.target.files);
          e.target.value = '';
        }}
      />
      <header>
        <div className="brand">
          <Aperture />
          PhotoScore
        </div>
        <nav>
          <button aria-pressed={!favorites} onClick={() => setFavorites(false)}>
            <Images />
            All photos
          </button>
          <button aria-pressed={favorites} onClick={() => setFavorites(true)}>
            <Heart />
            Favorites
          </button>
        </nav>
        <div className="actions">
          <button
            className="icon"
            aria-label="Settings"
            title="Settings"
            onClick={() => show('settings')}
          >
            <Settings2 />
          </button>
          <button
            className="action"
            aria-label="Export CSV"
            title="Export visible scores to CSV"
            disabled={busy || !visible.length}
            onClick={() => exportCsv(visible)}
          >
            <Download />
            <span>Export</span>
          </button>
          {!csvMode && (
            <button
              className="action primary"
              aria-label="Import photos"
              disabled={busy}
              onClick={() => show('import')}
            >
              <Upload />
              Import<span> photos</span>
            </button>
          )}
        </div>
      </header>
      {library.storageError && (
        <p className="warning" role="alert">
          Browser storage unavailable or full. Export scores before leaving.
        </p>
      )}
      {library.loading ? (
        <div className="empty">Opening library…</div>
      ) : csvMode && !photos.length ? (
        <div className="empty">
          <h2>No scores to display</h2>
          <p>Check that your CSV matches the photos directory.</p>
        </div>
      ) : !photo ? (
        <div className="empty">
          <Heart />
          <h2>No favorites yet</h2>
          <p>Click a heart or press F to shortlist a photo.</p>
          <button className="action" onClick={() => setFavorites(false)}>
            Browse all photos
          </button>
        </div>
      ) : (
        <main className={grid ? 'gallery' : ''}>
          <div className="viewer">
            <div className="line tools">
              <h1>
                {favorites
                  ? 'Favorites'
                  : demo
                    ? 'Mountain escapes'
                    : csvMode
                      ? 'CSV review'
                      : 'My photos'}
              </h1>
              {demo && <span className="sample">Sample</span>}
              {grid && sortBy}
              <div className="modes">
                <button
                  className="icon"
                  aria-label="Single photo"
                  title="Single photo"
                  aria-pressed={!grid}
                  onClick={() => setGrid(false)}
                >
                  <Picture />
                </button>
                <button
                  className="icon"
                  aria-label="Grid view"
                  title="Grid view"
                  aria-pressed={grid}
                  onClick={() => setGrid(true)}
                >
                  <LayoutGrid />
                </button>
              </div>
            </div>
            {grid ? (
              <div className="tiles">{thumbnails}</div>
            ) : (
              <>
                <div className="stage">
                  <PhotoImage
                    src={photo.src}
                    alt={photo.name}
                    onDoubleClick={() => show('expanded')}
                  />
                  <div className="overlay">
                    {!demo && !csvMode && (
                      <button
                        className="icon"
                        aria-label="Remove from library"
                        title="Remove from library"
                        disabled={busy}
                        onClick={() => show('remove')}
                      >
                        <Trash2 />
                      </button>
                    )}
                    <button
                      className="icon"
                      aria-label="Favorite"
                      title="Favorite (F)"
                      aria-pressed={photo.favorite}
                      disabled={busy}
                      onClick={() => toggle(photo)}
                    >
                      <Heart fill={photo.favorite ? 'currentColor' : 'none'} />
                    </button>
                    <button
                      className="icon"
                      aria-label="Expand photo"
                      title="Expand photo"
                      onClick={() => show('expanded')}
                    >
                      <Maximize />
                    </button>
                  </div>
                </div>
                <div className="line caption">
                  <b title={photo.name}>{photo.name}</b>
                  <span>
                    {photo.width} × {photo.height}
                  </span>
                  {arrows}
                </div>
              </>
            )}
          </div>
          {!grid && (
            <>
              <Analysis
                item={item}
                rank={ranked.indexOf(item) + 1}
                count={ranked.length}
                settings={() => show('settings')}
                ai={() => show('ai')}
                busy={busy}
              />
              <div className="film">
                <div className="line">
                  <h2>
                    {visible.length} {visible.length === 1 ? 'photo' : 'photos'}
                  </h2>
                  {sortBy}
                </div>
                <div className="strip">{thumbnails}</div>
              </div>
            </>
          )}
        </main>
      )}
      {(progress || message) && (
        <div role="status" className="toast">
          {progress || message}
          {progress ? (
            <button onClick={library.stop}>Stop</button>
          ) : (
            <button className="icon" aria-label="Dismiss" onClick={() => setMessage('')}>
              <X />
            </button>
          )}
        </div>
      )}
      {dragging && (
        <div className="drop">
          <Upload />
          Drop photos or a folder to score locally
        </div>
      )}
      {panel === 'import' && (
        <ImportDialog
          demo={demo}
          chooseFiles={() => files.current?.click()}
          chooseFolder={() => folder.current?.click()}
          close={close}
        />
      )}
      {panel === 'settings' && (
        <ScoringSettings
          mix={mix}
          changeWeight={changeWeight}
          csvMode={csvMode}
          demo={demo}
          busy={busy}
          clear={() => show('clear')}
          close={close}
        />
      )}
      {panel === 'remove' && photo && (
        <Modal title="Remove from library?" close={close}>
          <p>
            Remove the preview and scores for <b className="break-all">{photo.name}</b> from this
            browser. Your original file stays on disk.
          </p>
          <div className="line">
            <button className="action" onClick={close}>
              Cancel
            </button>
            <button
              className="action danger"
              onClick={() => {
                library.remove(photo.id);
                if (photos.length === 1) setFavorites(false);
                else if (visible.length > 1) move(index === visible.length - 1 ? -1 : 1);
                close();
              }}
            >
              Remove photo
            </button>
          </div>
        </Modal>
      )}
      {panel === 'clear' && (
        <Modal title="Clear library?" close={close}>
          <p>
            Remove all saved previews, favorites and scores from this browser. This cannot be
            undone. Original files are unaffected.
          </p>
          <div className="line">
            <button className="action" onClick={close}>
              Cancel
            </button>
            <button
              className="action danger"
              onClick={() => {
                library.clear();
                changeWeight(null);
                setFavorites(false);
                select('');
                close();
              }}
            >
              Remove all {photos.length} {photos.length === 1 ? 'photo' : 'photos'}
            </button>
          </div>
        </Modal>
      )}
      {panel === 'expanded' && photo && (
        <Modal title={photo.name} expanded close={close}>
          <PhotoImage src={photo.src} alt={photo.name} />
          {arrows}
        </Modal>
      )}
      {panel === 'ai' && photo && (
        <ReviewDialog
          photo={photo}
          pending={pending}
          close={close}
          review={(items, key) => {
            select(photo.id);
            library.review(items, key);
          }}
        />
      )}
    </div>
  );
}
