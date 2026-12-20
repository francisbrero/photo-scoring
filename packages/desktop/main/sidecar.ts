import { spawn, ChildProcess } from 'child_process';
import { randomBytes } from 'crypto';
import * as path from 'path';
import * as net from 'net';
import * as fs from 'fs';
import { app, type WebContents } from 'electron';

export class SidecarManager {
  private process: ChildProcess | null = null;
  private port: number | null = null;
  private readonly healthCheckInterval = 5000;
  private healthCheckTimer: NodeJS.Timeout | null = null;
  private readonly token = randomBytes(32).toString('hex');
  // Survives an engine restart while this Electron process is open.
  private readonly reviewKey = randomBytes(32).toString('hex');

  constructor(private readonly onRestart: () => void) {}

  authorizeRenderer(contents: WebContents): void {
    // Keep credentials out of page JavaScript, URLs and child frames. Only
    // the main renderer needs access to our sidecar.
    const owner = contents.id;
    contents.session.webRequest.onBeforeSendHeaders(
      { urls: ['http://127.0.0.1/*'] },
      (details, callback) => {
        const headers = details.requestHeaders;
        if (
          details.webContentsId === owner &&
          details.frame === contents.mainFrame &&
          this.isRunning() &&
          details.url.startsWith(`http://127.0.0.1:${this.port}/api/`)
        ) {
          headers['X-Photo-Score-Token'] = this.token;
        }
        callback({ requestHeaders: headers });
      },
    );
  }

  async start(): Promise<number> {
    this.port = await this.findAvailablePort();

    let command: string;
    let args: string[];
    let cwd: string;

    const sidecarExecutable = this.getSidecarExecutable();
    if (app.isPackaged && fs.existsSync(sidecarExecutable)) {
      // PyInstaller bundle - run the sidecar executable directly
      command = sidecarExecutable;
      args = ['--port', String(this.port), '--host', '127.0.0.1'];
      cwd = path.dirname(sidecarExecutable);
    } else if (!app.isPackaged) {
      // Development mode - use uv run
      const sidecarPath = this.getSidecarPath();
      command = 'uv';
      args = [
        'run',
        '--frozen',
        'uvicorn',
        'server:app',
        // Preview requests include the full path and content hash.
        '--no-access-log',
        '--port',
        String(this.port),
        '--host',
        '127.0.0.1',
      ];
      cwd = sidecarPath;
    } else {
      // Packaged but sidecar not found - this is an error
      const sidecarDir = path.join(process.resourcesPath, 'sidecar');
      let dirContents = 'directory does not exist';
      if (fs.existsSync(sidecarDir)) {
        dirContents = fs.readdirSync(sidecarDir).join(', ');
      }
      throw new Error(
        `Sidecar executable not found at ${sidecarExecutable}. ` +
          `Contents of sidecar dir: ${dirContents}`,
      );
    }

    this.process = spawn(command, args, {
      cwd,
      env: {
        ...process.env,
        PYTHONUNBUFFERED: '1',
        PHOTO_SCORE_SIDECAR_TOKEN: this.token,
        PHOTO_SCORE_REVIEW_KEY: this.reviewKey,
      },
      stdio: ['ignore', 'pipe', 'pipe'],
    });

    this.process.stdout?.on('data', (data) => {
      console.log(`[sidecar] ${data.toString().trim()}`);
    });

    this.process.stderr?.on('data', (data) => {
      console.error(`[sidecar] ${data.toString().trim()}`);
    });

    this.process.on('error', (error) => {
      console.error('Could not launch the photo sidecar:', error.message);
      this.process = null;
    });

    this.process.on('exit', (code) => {
      console.log(`Sidecar process exited with code ${code}`);
      this.process = null;
    });

    await this.waitForHealth();
    this.startHealthCheck();

    return this.port;
  }

  async stop(): Promise<void> {
    if (this.healthCheckTimer) {
      clearInterval(this.healthCheckTimer);
      this.healthCheckTimer = null;
    }

    if (this.process) {
      this.process.kill('SIGTERM');

      await new Promise<void>((resolve) => {
        const timeout = setTimeout(() => {
          if (this.process) {
            this.process.kill('SIGKILL');
          }
          resolve();
        }, 5000);

        this.process?.on('exit', () => {
          clearTimeout(timeout);
          resolve();
        });
      });

      this.process = null;
    }
  }

  getPort(): number | null {
    return this.port;
  }

  isRunning(): boolean {
    return this.process !== null && !this.process.killed;
  }

  private getSidecarPath(): string {
    if (app.isPackaged) {
      return path.join(process.resourcesPath, 'sidecar');
    }
    return path.join(__dirname, '../../sidecar');
  }

  private getSidecarExecutable(): string {
    const sidecarDir = path.join(process.resourcesPath, 'sidecar');
    if (process.platform === 'win32') {
      return path.join(sidecarDir, 'sidecar.exe');
    }
    return path.join(sidecarDir, 'sidecar');
  }

  private async findAvailablePort(): Promise<number> {
    return new Promise((resolve, reject) => {
      const server = net.createServer();
      server.unref();
      server.on('error', reject);
      server.listen(0, '127.0.0.1', () => {
        const address = server.address();
        if (address && typeof address === 'object') {
          const port = address.port;
          server.close(() => resolve(port));
        } else {
          reject(new Error('Failed to get port'));
        }
      });
    });
  }

  private async waitForHealth(maxAttempts = 30, intervalMs = 500): Promise<void> {
    for (let i = 0; i < maxAttempts; i++) {
      if (!this.isRunning()) throw new Error('Photo sidecar stopped during startup.');
      try {
        const response = await fetch(`http://127.0.0.1:${this.port}/health`);
        if (response.ok) {
          console.log('Sidecar health check passed');
          return;
        }
      } catch {
        // Sidecar not ready yet
      }
      await new Promise((resolve) => setTimeout(resolve, intervalMs));
    }
    throw new Error('Sidecar failed to start within timeout');
  }

  private startHealthCheck(): void {
    if (this.healthCheckTimer) return;
    this.healthCheckTimer = setInterval(async () => {
      if (!this.isRunning()) {
        console.log('Sidecar died, attempting restart...');
        try {
          await this.start();
          this.onRestart();
        } catch (error) {
          console.error('Failed to restart sidecar:', error);
        }
      }
    }, this.healthCheckInterval);
  }
}
