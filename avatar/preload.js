const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("homare", {
  readVrm: () => ipcRenderer.invoke("read-vrm"),
  readAnimation: (name) => ipcRenderer.invoke("read-animation", name),
  onCmd: (callback) => ipcRenderer.on("cmd", (_event, cmd) => callback(cmd)),
  reportFatal: (message) => ipcRenderer.send("fatal", message),
  setHover: (over) => ipcRenderer.send("hover", over),
  setMetrics: (m) => ipcRenderer.send("metrics", m),
  dragStart: () => ipcRenderer.send("drag-start"),
  dragEnd: () => ipcRenderer.send("drag-end"),
});
