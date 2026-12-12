const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("homare", {
  readVrm: () => ipcRenderer.invoke("read-vrm"),
  readAnimation: (name) => ipcRenderer.invoke("read-animation", name),
  onCmd: (callback) => ipcRenderer.on("cmd", (_event, cmd) => callback(cmd)),
  reportFatal: (message) => ipcRenderer.send("fatal", message),
  setHover: (over) => ipcRenderer.send("hover", over),
  dragStart: () => ipcRenderer.send("drag-start"),
  dragEnd: () => ipcRenderer.send("drag-end"),
  touch: (part) => ipcRenderer.send("touch", part),
  faceOptions: () => ipcRenderer.invoke("face-options"),
  readFaceFile: (name) => ipcRenderer.invoke("read-face-file", name),
  log: (message) => ipcRenderer.send("log", String(message)),
});
