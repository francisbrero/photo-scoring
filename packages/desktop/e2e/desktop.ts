import { homedir } from 'os';
import * as fs from 'fs/promises';
import * as path from 'path';
import { _electron as electron, type TestInfo } from '@playwright/test';
import { packagedPath } from './packaged';

// Every run gets a private library, score cache and model settings.
export async function launchDesktop(info: TestInfo) {
  const home = info.outputPath('profile');
  await fs.mkdir(home, { recursive: true });
  const packaged = info.project.name === 'packaged';
  return electron.launch({
    executablePath: packaged ? packagedPath() : undefined,
    args: [`--user-data-dir=${home}`, ...(packaged ? [] : [path.resolve('.')])],
    env: {
      ...process.env,
      UV_CACHE_DIR: process.env.UV_CACHE_DIR || path.join(homedir(), '.cache', 'uv'),
      HOME: home,
      USERPROFILE: home,
      NODE_ENV: info.project.name === 'development' ? 'development' : 'test',
      VITE_DEV_SERVER_URL: 'http://127.0.0.1:5174',
      OPENROUTER_API_KEY: '',
      PHOTO_SCORE_API_URL: 'http://127.0.0.1:1',
    },
  });
}
