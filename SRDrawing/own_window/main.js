// SR Drawing's own window (ADR-274). One program, one window per drawing; window_engine.py sets the engine up.
//     "SR Drawing.exe" --program=<this folder> --url=http://127.0.0.1:<port>/
// A second start hands its address to the program that is running and ends. An address that is open already has its
// window brought to the front; any other gets a new window. It shows only pages of this PC's own editor.
const { app, BrowserWindow, dialog, Menu, screen, session, shell } = require('electron');
const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');

const APP_ID = 'SparkRobotic.SRDrawing';
const ICON = path.join(__dirname, 'icon.ico');
const PLACE = path.join(app.getPath('userData'), 'place.json');     // start.js set that folder

app.setAppUserModelId(APP_ID);
// Chromium stops drawing a window it thinks is covered, and it was wrong about a second window on a locked PC (blank).
app.commandLine.appendSwitch('disable-features', 'CalculateNativeWinOcclusion');

function ours(address) {
  try {
    const u = new URL(address);
    return u.protocol === 'http:' && u.hostname === '127.0.0.1' && u.port !== '';
  } catch (e) { return false; }
}

function asked(argv) {
  const arg = argv.find((a) => a.startsWith('--url='));
  return arg && ours(arg.slice(6)) ? arg.slice(6) : null;
}

// A web page outside the editor, such as sparkCAD: Chrome when it is on this PC, else the default browser (ADR-259).
function openWeb(address) {
  if (!/^https?:\/\//i.test(address)) return;
  const chrome = ['ProgramFiles', 'ProgramFiles(x86)', 'LOCALAPPDATA'].filter((v) => process.env[v])
    .map((v) => path.join(process.env[v], 'Google', 'Chrome', 'Application', 'chrome.exe')).find((p) => fs.existsSync(p));
  if (chrome) spawn(chrome, [address], { detached: true, stdio: 'ignore' }).unref();
  else shell.openExternal(address);
}

function options() {
  return {
    width: 1500, height: 950, minWidth: 900, minHeight: 600, icon: ICON, title: 'SR Drawing', backgroundColor: '#e6e8ec',
    webPreferences: { contextIsolation: true, nodeIntegration: false, sandbox: true, plugins: true },
  };
}

// Windows may refuse the keyboard to a program the engineer did not just click; on top for a moment always shows it.
function front(win) {
  if (win.isMinimized()) win.restore();
  win.setAlwaysOnTop(true);
  win.show();
  win.focus();
  win.setAlwaysOnTop(false);
}

// The next drawing opens at the size and place of the last one.
function keepPlace(win) {
  try { fs.writeFileSync(PLACE, JSON.stringify({ ...win.getNormalBounds(), max: win.isMaximized() })); } catch (e) { /* the usual size then */ }
}

function place() {
  try {
    const p = JSON.parse(fs.readFileSync(PLACE, 'utf8'));
    const area = screen.getDisplayMatching(p).workArea;
    const width = Math.min(p.width, area.width), height = Math.min(p.height, area.height);
    const inside = (at, size, from, room) => Math.round(Math.max(from, Math.min(at, from + room - size)));
    return { width: Math.round(width), height: Math.round(height), x: inside(p.x, width, area.x, area.width),
             y: inside(p.y, height, area.y, area.height), max: p.max === true };
  } catch (e) { return {}; }
}

function guard(contents) {
  contents.setWindowOpenHandler(({ url }) => {
    if (ours(url)) return { action: 'allow', outlivesOpener: true, overrideBrowserWindowOptions: options() };  // the PDF
    openWeb(url);
    return { action: 'deny' };
  });
  // The page has changes that are not saved; the engine asks nothing itself. The question must not hold up the program:
  // another drawing can be opened while it is on screen.
  let asking = false;
  contents.on('will-prevent-unload', async () => {
    const win = BrowserWindow.fromWebContents(contents);
    if (asking || !win) return;
    asking = true;
    const { response } = await dialog.showMessageBox(win, {
      type: 'warning', title: 'SR Drawing', message: 'This drawing has changes that are not saved.',
      detail: 'They are kept on this PC for 12 hours and come back when you open the drawing again.',
      buttons: ['Keep editing', 'Close without saving'], defaultId: 0, cancelId: 0, noLink: true,
    });
    asking = false;
    if (response === 1 && !win.isDestroyed()) { keepPlace(win); win.destroy(); }
  });
  contents.on('will-navigate', (event) => {
    if (!ours(event.url)) { event.preventDefault(); openWeb(event.url); }
  });
}

function open(address) {
  const origin = new URL(address).origin;
  const there = BrowserWindow.getAllWindows().find((w) => {
    const now = w.webContents.getURL();
    return ours(now) && new URL(now).origin === origin && !new URL(now).pathname.startsWith('/api/');
  });
  if (there) return front(there);
  const { max, ...at } = place();
  const taken = BrowserWindow.getAllWindows().map((w) => w.getNormalBounds());
  if (at.x === undefined && taken.length) [at.x, at.y] = [taken[0].x, taken[0].y];
  while (taken.some((t) => t.x === at.x && t.y === at.y)) { at.x += 32; at.y += 32; }   // never exactly on another drawing
  const win = new BrowserWindow({ ...options(), ...at });
  if (max) win.maximize();
  win.on('close', () => keepPlace(win));
  win.loadURL(address);
  front(win);
}

if (!app.requestSingleInstanceLock({ url: asked(process.argv) })) {
  app.quit();
} else {
  app.on('web-contents-created', (_event, contents) => guard(contents));
  app.on('second-instance', (_event, _argv, _folder, more) => {
    if (more && more.url && ours(more.url)) open(more.url);
    else if (BrowserWindow.getAllWindows().length) front(BrowserWindow.getAllWindows()[0]);
  });
  app.on('window-all-closed', () => app.quit());
  app.whenReady().then(() => {
    Menu.setApplicationMenu(null);
    session.defaultSession.setPermissionRequestHandler((_contents, _what, answer) => answer(false));
    const first = asked(process.argv);
    if (first) open(first);
    else app.quit();
  });
}
