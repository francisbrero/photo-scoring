// File lists from the chooser are already flat. A dropped folder is a handle
// whose children must be enumerated in batches before scoring starts.
export type Source = File | FileSystemEntry;

export function droppedFiles(data: DataTransfer): Source[] {
  // The browser only grants access to the drop data during the event.
  const items = Array.from(data.items).filter((item) => item.kind === 'file');
  if (!items.length) return Array.from(data.files);
  const sources: Source[] = [];
  for (const item of items) {
    const entry = item.webkitGetAsEntry?.();
    const source = entry?.isDirectory ? entry : (item.getAsFile() ?? entry);
    if (source) sources.push(source);
  }
  return sources;
}

export async function expandFolders(sources: Source[], signal: AbortSignal) {
  const queue = [...sources];
  const files: Array<File | FileSystemFileEntry> = [];
  let unreadable = 0;
  for (const source of queue) {
    if (signal.aborted) break;
    if (source instanceof File) files.push(source);
    else if (source.isFile) files.push(source as FileSystemFileEntry);
    else if (source.isDirectory) {
      try {
        const reader = (source as FileSystemDirectoryEntry).createReader();
        while (!signal.aborted) {
          const batch = await new Promise<FileSystemEntry[]>((resolve, reject) =>
            reader.readEntries(resolve, reject),
          );
          if (!batch.length) break;
          for (const child of batch) queue.push(child);
        }
      } catch {
        unreadable++;
      }
    }
  }
  return { files, unreadable };
}

export function openSource(source: File | FileSystemFileEntry) {
  return source instanceof File
    ? source
    : new Promise<File>((resolve, reject) => source.file(resolve, reject));
}
