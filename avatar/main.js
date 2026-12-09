// ほまれのデスクトップアバター: 透明・最前面・クリック素通しのウィンドウを右下に出す。
// Python 本体と 127.0.0.1 の TCP でつながり、JSON を1行ずつ受け取って画面（renderer）に渡す。
// （Windows の Electron は標準入力を読めないため TCP を使う）
const { app, BrowserWindow, screen, ipcMain } = require("electron");
const fs = require("fs");
const path = require("path");
const net = require("net");
const readline = require("readline");

function arg(name, fallback) {
  const i = process.argv.indexOf(`--${name}`);
  return i >= 0 ? process.argv[i + 1] : fallback;
}

const vrmPath = arg("vrm");
const W = parseInt(arg("width", "360"), 10);
const H = parseInt(arg("height", "600"), 10);
const PORT = parseInt(arg("port", "0"), 10);

app.whenReady().then(() => {
  const area = screen.getPrimaryDisplay().workArea;
  const win = new BrowserWindow({
    width: W,
    height: H,
    x: area.x + area.width - W,
    y: area.y + area.height - H,
    transparent: true,
    frame: false,
    alwaysOnTop: true,
    skipTaskbar: true,
    resizable: false,
    hasShadow: false,
    focusable: false, // 作業中のウィンドウからフォーカスを奪わない
    show: false,
    webPreferences: { preload: path.join(__dirname, "preload.js") },
  });
  win.setAlwaysOnTop(true, "screen-saver");
  win.setIgnoreMouseEvents(true); // クリックは後ろのウィンドウへ

  ipcMain.handle("read-vrm", () => fs.promises.readFile(vrmPath));
  // VRM を表示できなかったら、見えない窓を残さずに終わる（理由は avatar.log に残る）
  ipcMain.on("fatal", (_event, message) => {
    process.stderr.write(`[avatar] 表示できませんでした: ${message}\n`);
    app.exit(1);
  });
  // 画面側のエラーを標準エラーに出す（不具合を調べるため）
  win.webContents.on("console-message", (event) => {
    if (event.level === "error" || event.level === "warning") process.stderr.write(`[avatar] ${event.message}\n`);
  });
  win.loadFile(path.join(__dirname, "index.html"));
  win.once("ready-to-show", () => win.showInactive());

  const conn = net.connect(PORT, "127.0.0.1");
  conn.setEncoding("utf8");
  conn.on("error", () => app.quit());
  const rl = readline.createInterface({ input: conn });
  rl.on("line", (line) => {
    let cmd;
    try {
      cmd = JSON.parse(line);
    } catch {
      return;
    }
    if ("visible" in cmd) {
      if (cmd.visible) win.showInactive();
      else win.hide();
    }
    win.webContents.send("cmd", cmd);
  });
  rl.on("close", () => app.quit()); // Python 本体が終わったら（接続が切れたら）一緒に終わる
});

app.on("window-all-closed", () => app.quit());
