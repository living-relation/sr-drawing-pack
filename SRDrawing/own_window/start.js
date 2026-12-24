// Copied into the window engine when it is set up (window_engine.py). It starts main.js from the SR Tools folder on this
// PC, so an SR Tools update changes the window without a new download. Started without SR Drawing (a pin on the taskbar,
// for example) it brings the open drawing forward, or says how to open one.
const { app, dialog } = require('electron');
const path = require('path');

const from = process.argv.find((a) => a.startsWith('--program='));
app.setPath('userData', path.join(process.env.LOCALAPPDATA || app.getPath('appData'), 'SRDrawing', 'window'));
if (from) require(path.join(from.slice(10), 'main.js'));
else if (!app.requestSingleInstanceLock({})) app.quit();
else {
  app.whenReady().then(() => dialog.showMessageBox({
    type: 'info', title: 'SR Drawing', message: 'SR Drawing opens from Fusion.',
    detail: 'Open a design in Fusion and click SR Drawing on the SR Tools tab.', buttons: ['OK'], noLink: true,
  })).then(() => app.quit());
}
