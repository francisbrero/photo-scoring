import { ipcMain, dialog, BrowserWindow, shell } from 'electron';
import { SidecarManager } from './sidecar';
import type { DirectoryPurpose } from './preload';

const titles: Record<DirectoryPurpose, string> = {
  photos: 'Select Photo Folder',
  copy: 'Copy original photos to',
  keepers: 'Choose a folder of original keepers',
  saveEdit: 'Save a new blind edit outside the photo folder',
  openEdit: 'Choose the blind edit folder or its sheets folder',
  travel: 'Choose the test folder containing Photos and AI picks',
};

export function setupIpcHandlers(sidecar: SidecarManager): void {
  ipcMain.on('shell:showItemInFolder', (_event, filePath: string) => {
    shell.showItemInFolder(filePath);
  });

  ipcMain.handle('sidecar:getPort', () => sidecar.getPort());

  ipcMain.handle('dialog:openDirectory', async (event, purpose: DirectoryPurpose) => {
    const window = BrowserWindow.fromWebContents(event.sender);
    if (!window || window.isDestroyed()) return null;
    const destination = purpose === 'copy' || purpose === 'saveEdit';
    const result = await dialog.showOpenDialog(window, {
      properties: destination ? ['openDirectory', 'createDirectory'] : ['openDirectory'],
      title: titles[purpose],
    });
    return result.canceled ? null : (result.filePaths[0] ?? null);
  });
}
