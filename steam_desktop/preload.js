'use strict';

const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('cyberpondDesktop', {
  isElectron: true,
  /**
   * Toggle desktop mini Always-On-Top widget mode (440x560 vs 1360x860).
   * @param {boolean} flag
   * @returns {Promise<{ok: boolean, isMini: boolean}>}
   */
  setMiniMode(flag) {
    return ipcRenderer.invoke('cyberpond:set-mini-mode', Boolean(flag));
  },
});
