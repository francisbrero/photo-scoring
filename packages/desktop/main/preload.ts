import { contextBridge, ipcRenderer } from 'electron';

function subscribe(event: 'menu:open-folder' | 'sidecar:ready', callback: () => void) {
  const receive = () => callback();
  ipcRenderer.on(event, receive);
  return () => {
    ipcRenderer.removeListener(event, receive);
  };
}

const electronAPI = {
  sidecar: {
    getPort: (): Promise<number | null> => ipcRenderer.invoke('sidecar:getPort'),
    onRestart: (callback: () => void) => subscribe('sidecar:ready', callback),
  },
  dialog: {
    openDirectory: (destination = false): Promise<string | null> =>
      ipcRenderer.invoke('dialog:openDirectory', destination),
  },
  shell: {
    showItemInFolder: (filePath: string) => ipcRenderer.send('shell:showItemInFolder', filePath),
  },
  onOpenFolder: (callback: () => void) => subscribe('menu:open-folder', callback),
};

export type ElectronAPI = typeof electronAPI;
contextBridge.exposeInMainWorld('electron', electronAPI);
