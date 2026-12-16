import { ipcMain, dialog, BrowserWindow, shell } from 'electron';
import { SidecarManager } from './sidecar';

export function setupIpcHandlers(sidecar: SidecarManager): void {
  ipcMain.on('shell:showItemInFolder', (_event, filePath: string) => {
    shell.showItemInFolder(filePath);
  });

  ipcMain.handle('sidecar:getPort', () => sidecar.getPort());

  ipcMain.handle('dialog:openDirectory', async (event, destination: boolean) => {
    const window = BrowserWindow.fromWebContents(event.sender);
    if (!window || window.isDestroyed()) return null;
    const result = await dialog.showOpenDialog(window, {
      properties: destination ? ['openDirectory', 'createDirectory'] : ['openDirectory'],
      title: destination ? 'Copy original photos to' : 'Select Photo Folder',
    });
    return result.canceled ? null : (result.filePaths[0] ?? null);
  });
}
