import { contextBridge, ipcRenderer } from 'electron';

function subscribe(event: 'menu:open-folder' | 'sidecar:ready', callback: () => void) {
  const receive = () => callback();
  ipcRenderer.on(event, receive);
  return () => {
    ipcRenderer.removeListener(event, receive);
  };
}

export type DirectoryPurpose = 'photos' | 'copy' | 'keepers' | 'saveEdit' | 'openEdit' | 'travel';

const electronAPI = {
  sidecar: {
    getPort: (): Promise<number | null> => ipcRenderer.invoke('sidecar:getPort'),
    onRestart: (callback: () => void) => subscribe('sidecar:ready', callback),
  },
  dialog: {
    openDirectory: (purpose: DirectoryPurpose = 'photos'): Promise<string | null> =>
      ipcRenderer.invoke('dialog:openDirectory', purpose),
  },
  shell: {
    showItemInFolder: (filePath: string) => ipcRenderer.send('shell:showItemInFolder', filePath),
  },
  onOpenFolder: (callback: () => void) => subscribe('menu:open-folder', callback),
};

export type ElectronAPI = typeof electronAPI;
contextBridge.exposeInMainWorld('electron', electronAPI);
