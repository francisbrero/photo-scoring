import { app, BrowserWindow, Menu, shell } from 'electron';
import * as path from 'path';
import { setupIpcHandlers } from './ipc';
import { SidecarManager } from './sidecar';

// Handle EPIPE errors gracefully (occurs when writing to closed pipes)
process.stdout.on('error', (err) => {
  if (err.code === 'EPIPE') return;
  throw err;
});
process.stderr.on('error', (err) => {
  if (err.code === 'EPIPE') return;
  throw err;
});

let mainWindow: BrowserWindow | null = null;
let sidecarManager: SidecarManager | null = null;

const isDev = !app.isPackaged && process.env.NODE_ENV === 'development';
// Playwright supplies a private profile. Keep test windows off the user's
// screen and out of the Dock, including when opening an extracted package.
const hiddenTest =
  process.env.PHOTO_SCORE_TEST_HIDDEN === '1' && app.commandLine.hasSwitch('user-data-dir');
if (hiddenTest && process.platform === 'darwin') app.setActivationPolicy('accessory');

function createWindow(): void {
  mainWindow = new BrowserWindow({
    width: 1400,
    height: 900,
    minWidth: 800,
    minHeight: 600,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      backgroundThrottling: !hiddenTest,
    },
    titleBarStyle: process.platform === 'darwin' ? 'hiddenInset' : 'default',
    show: false,
    focusable: !hiddenTest,
  });

  const contents = mainWindow.webContents;
  sidecarManager?.authorizeRenderer(contents);
  contents.on('will-navigate', (event) => event.preventDefault());
  contents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith('https://')) void shell.openExternal(url);
    return { action: 'deny' };
  });

  if (!hiddenTest) {
    mainWindow.once('ready-to-show', () => mainWindow?.show());
  }

  if (isDev) {
    const devServerUrl = process.env.VITE_DEV_SERVER_URL || 'http://localhost:5174';
    mainWindow.loadURL(devServerUrl);
  } else {
    mainWindow.loadFile(path.join(__dirname, '../renderer/index.html'));
  }

  mainWindow.on('closed', () => {
    mainWindow = null;
  });
}

function createMenu(): void {
  const template: Electron.MenuItemConstructorOptions[] = [
    {
      label: app.name,
      submenu: [
        { role: 'about' },
        { type: 'separator' },
        { role: 'services' },
        { type: 'separator' },
        { role: 'hide' },
        { role: 'hideOthers' },
        { role: 'unhide' },
        { type: 'separator' },
        { role: 'quit' },
      ],
    },
    {
      label: 'File',
      submenu: [
        {
          label: 'Open Folder...',
          accelerator: 'CmdOrCtrl+O',
          click: () => {
            mainWindow?.webContents.send('menu:open-folder');
          },
        },
        { type: 'separator' },
        { role: 'close' },
      ],
    },
    {
      label: 'Edit',
      submenu: [
        { role: 'undo' },
        { role: 'redo' },
        { type: 'separator' },
        { role: 'cut' },
        { role: 'copy' },
        { role: 'paste' },
        { role: 'selectAll' },
      ],
    },
    {
      label: 'View',
      submenu: [
        { role: 'reload' },
        { role: 'forceReload' },
        { role: 'toggleDevTools' },
        { type: 'separator' },
        { role: 'resetZoom' },
        { role: 'zoomIn' },
        { role: 'zoomOut' },
        { type: 'separator' },
        { role: 'togglefullscreen' },
      ],
    },
    {
      label: 'Window',
      submenu: [{ role: 'minimize' }, { role: 'zoom' }, { type: 'separator' }, { role: 'front' }],
    },
  ];

  const menu = Menu.buildFromTemplate(template);
  Menu.setApplicationMenu(menu);
}

async function initializeSidecar(): Promise<void> {
  sidecarManager = new SidecarManager(() => {
    mainWindow?.webContents.send('sidecar:ready');
  });

  try {
    const port = await sidecarManager.start();
    console.log(`Sidecar started on port ${port}`);
  } catch (error) {
    console.error('Failed to start sidecar:', error);
  }
}

app.whenReady().then(async () => {
  await initializeSidecar();

  setupIpcHandlers(sidecarManager!);
  createMenu();
  createWindow();

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow();
    }
  });
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') {
    app.quit();
  }
});

let stopping = false;
app.on('before-quit', (event) => {
  if (!sidecarManager || stopping) return;
  event.preventDefault();
  stopping = true;
  void sidecarManager.stop().finally(() => app.quit());
});
