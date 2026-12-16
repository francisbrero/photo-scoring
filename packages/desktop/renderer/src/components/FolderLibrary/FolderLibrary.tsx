import { Folder, FolderOpen, Plus, X } from 'lucide-react';
import type { FolderInfo } from '../../hooks/usePhotos';

interface FolderLibraryProps {
  folders: FolderInfo[];
  currentPath: string | null;
  onSelectFolder: (path: string) => void;
  onRemoveFolder: (path: string) => void;
  onAddFolder: () => void;
}

export function FolderLibrary({
  folders,
  currentPath,
  onSelectFolder,
  onRemoveFolder,
  onAddFolder,
}: FolderLibraryProps) {
  return (
    <aside className="w-[clamp(180px,19vw,252px)] bg-gray-800 border-r border-gray-700 flex flex-col h-full shrink-0">
      <div className="flex items-center justify-between pl-6 pr-4 pt-5 pb-3">
        <h2 className="text-base font-semibold">Library</h2>
        <button onClick={onAddFolder} className="tool" title="Add folder">
          <Plus size={20} />
        </button>
      </div>
      {folders.length === 0 ? (
        <p className="mx-6 text-sm text-gray-400 leading-relaxed">
          Folders you open will appear here.
        </p>
      ) : (
        <ul className="overflow-y-auto space-y-1 px-3">
          {folders.map((folder) => {
            const active = folder.path === currentPath;
            return (
              <li
                key={folder.path}
                className={
                  'flex items-center group rounded-lg pr-1 ' +
                  (active ? 'bg-violet-300/10 text-violet-300' : 'hover:bg-gray-700 text-gray-300')
                }
              >
                <button
                  onClick={() => onSelectFolder(folder.path)}
                  title={folder.path}
                  aria-current={active}
                  className="flex flex-1 items-center gap-2.5 min-w-0 px-3 py-3 text-left"
                >
                  {active ? (
                    <FolderOpen size={18} className="shrink-0" />
                  ) : (
                    <Folder size={18} className="shrink-0" />
                  )}
                  <span className="text-sm font-medium truncate">{folder.name}</span>
                </button>
                <button
                  title="Remove from library"
                  aria-label={'Remove ' + folder.name + ' from library'}
                  onClick={() => onRemoveFolder(folder.path)}
                  className="tool opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
                >
                  <X size={15} />
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </aside>
  );
}
