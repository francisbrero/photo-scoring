import type { Photo } from './scoring';

const store = 'photos';
type Preview = Photo['src'] | ArrayBuffer;
type SavedPhoto = Omit<Photo, 'src' | 'thumb'> & { src: Preview; thumb: Preview };
let connection: Promise<IDBDatabase> | undefined;
let storeBytes = false;
function connect(): Promise<IDBDatabase> {
  connection ??= new Promise<IDBDatabase>((resolve, reject) => {
    const open = indexedDB.open('photoscore-local', 1);
    open.onupgradeneeded = () => open.result.createObjectStore(store, { keyPath: 'id' });
    open.onerror = () => {
      connection = undefined;
      reject(open.error);
    };
    open.onsuccess = () => {
      const db = open.result;
      db.onversionchange = () => {
        db.close();
        connection = undefined;
      };
      db.onclose = () => {
        connection = undefined;
      };
      resolve(db);
    };
  });
  return connection;
}

function preview(value: Preview) {
  if (!(value instanceof ArrayBuffer)) return value;
  storeBytes = true;
  return new Blob([value], { type: 'image/jpeg' });
}

export async function loadPhotos(): Promise<Photo[]> {
  const db = await connect();
  const rows = await new Promise<SavedPhoto[]>((resolve, reject) => {
    const request = db.transaction(store).objectStore(store).getAll();
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
  return rows.map((row) => ({ ...row, src: preview(row.src), thumb: preview(row.thumb) }));
}

async function write(change: (photos: IDBObjectStore) => void) {
  const db = await connect();
  return new Promise<void>((resolve, reject) => {
    const tx = db.transaction(store, 'readwrite');
    change(tx.objectStore(store));
    tx.oncomplete = () => resolve();
    tx.onabort = () => reject(tx.error);
  });
}

// A conversion to bytes may finish after a subsequent favorite toggle or delete.
// Commit changes in the order they were requested, even if an earlier write failed.
let pending = Promise.resolve();
function enqueue(change: () => Promise<void>) {
  const result = pending.then(change);
  pending = result.catch(() => {});
  return result;
}

export function savePhoto(photo: Photo) {
  return enqueue(async () => {
    if (!storeBytes) {
      try {
        await write((photos) => photos.put(photo));
        return;
      } catch (error) {
        // Some private WebKit sessions support IndexedDB but reject Blob values.
        if (
          !(error instanceof DOMException) ||
          !['UnknownError', 'DataCloneError'].includes(error.name)
        ) {
          throw error;
        }
      }
    }
    const bytes = (value: Photo['src']) =>
      typeof value === 'string' ? value : value.arrayBuffer();
    const [src, thumb] = await Promise.all([bytes(photo.src), bytes(photo.thumb)]);
    await write((photos) => photos.put({ ...photo, src, thumb }));
    storeBytes = true;
  });
}

// Keep the original stored previews in their existing format. In particular,
// a favorite toggle should not wait for two new JPEG byte conversions.
export function updatePhoto(id: string, changes: Pick<Photo, 'favorite'> | Pick<Photo, 'ai'>) {
  return enqueue(() =>
    write((photos) => {
      const current = photos.get(id);
      current.onsuccess = () => {
        if (current.result) photos.put({ ...current.result, ...changes });
      };
    }),
  );
}

export function deletePhoto(id: string) {
  return enqueue(() => write((photos) => photos.delete(id)));
}

export function clearPhotos() {
  return enqueue(() => write((photos) => photos.clear()));
}
