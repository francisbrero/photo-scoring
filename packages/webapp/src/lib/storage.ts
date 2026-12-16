/** Upload temporary originals directly to the private Supabase bucket. */
import { supabase } from './supabase';

const bucket = supabase.storage.from('photos');
const concurrency = 5;

interface UploadedFile {
  original_name: string;
  storage_path: string;
  size: number;
}

export async function uploadFilesToStorage(
  files: File[],
  userId: string,
  jobId: string,
  onProgress: (completed: number) => void,
  signal: AbortSignal,
) {
  const uploaded: UploadedFile[] = [];
  try {
    for (let index = 0; index < files.length; index += concurrency) {
      signal.throwIfAborted();
      // Wait for this batch's in-flight uploads before cleaning up a failure.
      const results = await Promise.allSettled(
        files.slice(index, index + concurrency).map(async (file) => {
          const ext = file.name.split('.').pop();
          const storage_path = ['triage', userId, jobId, crypto.randomUUID() + '.' + ext].join('/');
          const { error } = await bucket.upload(storage_path, file, { contentType: file.type });
          if (error) throw Error('Could not upload ' + file.name + '. ' + error.message);
          return { original_name: file.name, storage_path, size: file.size };
        }),
      );
      for (const result of results) {
        if (result.status === 'fulfilled') uploaded.push(result.value);
      }
      const failed = results.find((result) => result.status === 'rejected');
      if (failed) throw failed.reason;
      onProgress(uploaded.length);
    }
    signal.throwIfAborted();
    return uploaded;
  } catch (error) {
    await deleteUploadedFiles(uploaded);
    throw error;
  }
}

export async function deleteUploadedFiles(files: UploadedFile[]) {
  for (let index = 0; index < files.length; index += 500) {
    const paths = files.slice(index, index + 500).map((file) => file.storage_path);
    const { error } = await bucket.remove(paths);
    if (error) console.warn('Temporary files could not be removed.', error.message);
  }
}
