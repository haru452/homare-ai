const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("homare", {
  readVrm: () => ipcRenderer.invoke("read-vrm"),
  onCmd: (callback) => ipcRenderer.on("cmd", (_event, cmd) => callback(cmd)),
  reportFatal: (message) => ipcRenderer.send("fatal", message),
});
