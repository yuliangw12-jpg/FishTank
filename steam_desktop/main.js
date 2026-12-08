'use strict';

const { app, BrowserWindow, ipcMain, shell } = require('electron');
const { spawn, execSync } = require('child_process');
const fs = require('fs');
const http = require('http');
const path = require('path');

const BRIDGE_HOST = '127.0.0.1';
const BRIDGE_PORT = 19820;
const BRIDGE_URL = `http://${BRIDGE_HOST}:${BRIDGE_PORT}`;
const BRIDGE_ORIGIN = new URL(BRIDGE_URL).origin;
const HEALTH_URL = `${BRIDGE_URL}/api/state`;
const FULL_SIZE = { width: 1380, height: 880 };
const MINI_SIZE = { width: 430, height: 600 };

let mainWindow = null;
let bridgeProcess = null;
let isQuitting = false;
let bridgeLogs = [];
let lastStartupErrorUrl = '';

/**
 * Check whether a URL hostname points to localhost / loopback.
 */
function isLocalHostname(hostname) {
  const normalized = String(hostname || '').replace(/^\[|\]$/g, '').toLowerCase();
  return normalized === '127.0.0.1' || normalized === 'localhost' || normalized === '::1';
}

/**
 * Resolve root folder containing Python `client/` package.
 */
function resolveProjectRoot() {
  if (app.isPackaged) {
    return process.resourcesPath;
  }
  return path.resolve(__dirname, '..');
}

/**
 * Check whether an executable exists on PATH.
 */
function commandExists(cmd) {
  try {
    const checker = process.platform === 'win32' ? `where ${cmd}` : `command -v ${cmd}`;
    execSync(checker, { stdio: 'ignore' });
    return true;
  } catch {
    return false;
  }
}

/**
 * Pick the best Python launch command (`uv`, local `.venv`, or system `python3`).
 */
function resolveBridgeCommand(projectRoot) {
  const venvPython =
    process.platform === 'win32'
      ? path.join(projectRoot, '.venv', 'Scripts', 'python.exe')
      : path.join(projectRoot, '.venv', 'bin', 'python');

  if (fs.existsSync(venvPython)) {
    return { cmd: venvPython, args: ['-m', 'client.bridge'] };
  }
  if (commandExists('uv')) {
    return { cmd: 'uv', args: ['run', 'python', '-m', 'client.bridge'] };
  }
  const sysPython = process.platform === 'win32' ? 'python' : 'python3';
  return { cmd: sysPython, args: ['-m', 'client.bridge'] };
}

/**
 * Probe local bridge HTTP endpoint once and verify CyberPond JSON payload.
 */
function checkBridgeAlive() {
  return new Promise((resolve) => {
    let settled = false;
    const finish = (ok) => {
      if (!settled) {
        settled = true;
        resolve(ok);
      }
    };

    const req = http.get(HEALTH_URL, { timeout: 1200 }, (res) => {
      if (res.statusCode !== 200) {
        res.resume();
        finish(false);
        return;
      }

      const chunks = [];
      let totalBytes = 0;
      const MAX_BYTES = 2 * 1024 * 1024;

      res.on('data', (chunk) => {
        totalBytes += chunk.length;
        if (totalBytes > MAX_BYTES) {
          res.destroy();
          finish(false);
          return;
        }
        chunks.push(chunk);
      });
      res.on('end', () => {
        try {
          const parsed = JSON.parse(Buffer.concat(chunks).toString('utf8'));
          const isValid =
            Boolean(parsed && typeof parsed === 'object') &&
            (Object.prototype.hasOwnProperty.call(parsed, 'local_pets') ||
              Object.prototype.hasOwnProperty.call(parsed, 'client_id'));
          finish(isValid);
        } catch {
          finish(false);
        }
      });
      res.on('error', () => finish(false));
    });

    req.on('error', () => finish(false));
    req.on('timeout', () => {
      req.destroy();
      finish(false);
    });
  });
}

/**
 * Spawn `python -m client.bridge` if not already listening on 127.0.0.1:19820.
 */
async function ensureBridgeRunning() {
  const alreadyUp = await checkBridgeAlive();
  if (alreadyUp) {
    return true;
  }

  const projectRoot = resolveProjectRoot();
  const { cmd, args } = resolveBridgeCommand(projectRoot);
  const env = {
    ...process.env,
    PYTHONUNBUFFERED: '1',
    PYTHONPATH: projectRoot,
  };

  bridgeLogs = [];
  const proc = spawn(cmd, args, {
    cwd: projectRoot,
    env,
    stdio: ['ignore', 'pipe', 'pipe'],
    detached: process.platform !== 'win32',
    windowsHide: true,
  });
  bridgeProcess = proc;

  const recordLog = (chunk) => {
    const text = chunk.toString('utf8').trim();
    if (!text) return;
    bridgeLogs.push(text);
    if (bridgeLogs.length > 40) bridgeLogs.shift();
  };

  let procExited = false;
  proc.stdout?.on('data', recordLog);
  proc.stderr?.on('data', recordLog);
  proc.on('error', (err) => {
    procExited = true;
    recordLog(`[bridge spawn error: ${err.message}]`);
    if (bridgeProcess === proc) bridgeProcess = null;
  });
  proc.on('exit', (code, signal) => {
    procExited = true;
    if (!isQuitting) {
      recordLog(`[bridge exited with code ${code}${signal ? ` signal ${signal}` : ''}]`);
    }
    if (bridgeProcess === proc) bridgeProcess = null;
  });

  const deadline = Date.now() + 20000;
  while (Date.now() < deadline) {
    if (isQuitting) {
      return false;
    }
    if (await checkBridgeAlive()) {
      return true;
    }
    if (procExited || proc.exitCode !== null || proc.signalCode !== null) {
      return await checkBridgeAlive();
    }
    await new Promise((r) => setTimeout(r, 250));
  }
  return false;
}

/**
 * Terminate spawned local bridge child (and its process group) cleanly.
 */
function stopBridgeProcess() {
  const proc = bridgeProcess;
  if (!proc) return;
  bridgeProcess = null;

  if (proc.exitCode !== null || proc.signalCode !== null) {
    return;
  }

  if (process.platform === 'win32') {
    try {
      spawn('taskkill', ['/pid', String(proc.pid), '/t', '/f'], { windowsHide: true });
    } catch {
      try {
        proc.kill();
      } catch {
        // Process already exited.
      }
    }
    return;
  }

  const signalGroupOrProc = (sig) => {
    if (typeof proc.pid === 'number' && proc.pid > 0) {
      try {
        process.kill(-proc.pid, sig);
        return;
      } catch {
        // Fall back to direct child signaling if group signaling failed.
      }
    }
    proc.kill(sig);
  };

  try {
    signalGroupOrProc('SIGTERM');
    const killTimer = setTimeout(() => {
      if (proc.exitCode === null && proc.signalCode === null) {
        try {
          signalGroupOrProc('SIGKILL');
        } catch {
          // Process already exited.
        }
      }
    }, 1500);
    proc.once('exit', () => clearTimeout(killTimer));
  } catch {
    // Process already exited.
  }
}

/**
 * Render an offline error page if the Python bridge failed to boot.
 */
function buildStartupErrorDataUrl() {
  const logHtml = bridgeLogs.join('\n').replace(/[<>&]/g, (c) => ({ '<': '&lt;', '>': '&gt;', '&': '&amp;' }[c]));
  const html = `<!doctype html>
<html lang="zh-CN">
<head><meta charset="utf-8"><title>鱼缸 启动异常</title>
<style>
  body { margin:0; font-family: system-ui, sans-serif; background:#101327; color:#ECF6FF; display:grid; place-items:center; min-height:100vh; padding:24px; }
  main { max-width:640px; background:#151B38; border:1px solid #2A3566; border-radius:12px; padding:24px; }
  h1 { margin:0 0 12px; font-size:20px; color:#38BDF8; }
  p { color:#9BB0D4; line-height:1.6; }
  pre { background:#0B0F22; border:1px solid #25305C; padding:12px; border-radius:8px; overflow:auto; max-height:220px; font-size:12px; color:#FB7185; }
</style></head>
<body><main>
  <h1>鱼缸本地引擎启动失败</h1>
  <p>未能连接到 <code>${BRIDGE_URL}</code>。请确认鱼缸项目目录已安装 Python 3.11+ 与 <code>uv sync</code> 依赖，然后重启桌面客户端。</p>
  <pre>${logHtml || 'No stdout/stderr captured from client.bridge'}</pre>
</main></body></html>`;
  const dataUrl = `data:text/html;charset=utf-8,${encodeURIComponent(html)}`;
  lastStartupErrorUrl = dataUrl;
  return dataUrl;
}

/**
 * Create main desktop Electron window.
 */
async function createMainWindow() {
  mainWindow = new BrowserWindow({
    width: FULL_SIZE.width,
    height: FULL_SIZE.height,
    minWidth: 400,
    minHeight: 520,
    backgroundColor: '#101327',
    title: '鱼缸 · AI 自主社交广场',
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });

  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    try {
      const parsed = new URL(url);
      const isHttp = parsed.protocol === 'http:' || parsed.protocol === 'https:';
      const isLocalOpenIdStart =
        isLocalHostname(parsed.hostname) &&
        parsed.pathname === '/api/server/auth/openid/start' &&
        parsed.origin !== BRIDGE_ORIGIN;
      if (isHttp && (!isLocalHostname(parsed.hostname) || isLocalOpenIdStart)) {
        shell.openExternal(url);
      }
    } catch {
      // Ignore malformed or disallowed URLs.
    }
    return { action: 'deny' };
  });

  mainWindow.webContents.on('will-navigate', (event, navUrl) => {
    if (lastStartupErrorUrl && navUrl === lastStartupErrorUrl) {
      return;
    }
    try {
      const parsed = new URL(navUrl);
      if (parsed.origin === BRIDGE_ORIGIN) {
        return;
      }
    } catch {
      // Malformed navigation URL: block below.
    }
    event.preventDefault();
  });

  mainWindow.on('closed', () => {
    mainWindow = null;
  });

  const ready = await ensureBridgeRunning();
  if (!mainWindow || mainWindow.isDestroyed()) return;
  if (ready) {
    await mainWindow.loadURL(BRIDGE_URL);
  } else {
    await mainWindow.loadURL(buildStartupErrorDataUrl());
  }
}

ipcMain.handle('cyberpond:set-mini-mode', (_event, isMini) => {
  if (!mainWindow || mainWindow.isDestroyed()) {
    return { ok: false, isMini: false };
  }
  const mini = Boolean(isMini);
  if (mini) {
    if (mainWindow.isMaximized()) mainWindow.unmaximize();
    mainWindow.setAlwaysOnTop(true, 'floating');
    mainWindow.setSize(MINI_SIZE.width, MINI_SIZE.height, true);
  } else {
    mainWindow.setAlwaysOnTop(false);
    mainWindow.setSize(FULL_SIZE.width, FULL_SIZE.height, true);
  }
  return { ok: true, isMini: mini };
});

app.whenReady().then(createMainWindow);

app.on('before-quit', () => {
  isQuitting = true;
  stopBridgeProcess();
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') {
    app.quit();
  }
});

app.on('activate', () => {
  if (BrowserWindow.getAllWindows().length === 0) {
    createMainWindow();
  }
});
