// ほまれのデスクトップアバター: 透明・最前面・クリック素通しのウィンドウを右下に出す。
// Python 本体と 127.0.0.1 の TCP でつながり、JSON を1行ずつ受け取って画面（renderer）に渡す。
// （Windows の Electron は標準入力を読めないため TCP を使う）
const { app, BrowserWindow, screen, ipcMain, session } = require("electron");
const fs = require("fs");
const path = require("path");
const net = require("net");
const readline = require("readline");
const { step, clampX } = require("./motion.js");

function arg(name, fallback) {
  const i = process.argv.indexOf(`--${name}`);
  return i >= 0 ? process.argv[i + 1] : fallback;
}

const vrmPath = arg("vrm");
const W = parseInt(arg("width", "360"), 10);
const H = parseInt(arg("height", "600"), 10);
const PORT = parseInt(arg("port", "0"), 10);
const FACE = process.argv.includes("--face"); // 配信モードのときだけ、カメラで顔の動きをまねる
const CAMERA = arg("camera", null);
const FACE_FILES = {
  wasm: path.join(__dirname, "node_modules", "@mediapipe", "tasks-vision", "wasm", "vision_wasm_internal.wasm"),
  model: path.join(__dirname, "models", "face_landmarker.task"),
};
const TICK_MS = 16;
const RECT_INTERVAL_MS = 100; // 場所の知らせは多くても10回/秒

app.whenReady().then(() => {
  // カメラは顔の読み取りを頼まれたときだけ許す（それ以外の許可はすべて断る）
  session.defaultSession.setPermissionRequestHandler((_wc, permission, callback) => callback(FACE && permission === "media"));
  session.defaultSession.setPermissionCheckHandler((_wc, permission) => FACE && permission === "media");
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
  // ふだんはクリックを後ろのウィンドウへ通す。マウスの動きだけは画面側に届け、体の上かどうかを調べる
  win.setIgnoreMouseEvents(true, { forward: true });

  // 位置と動き: mode は stand（立つ）/ held（つままれている）/ fall（落ちている）
  let body = { x: area.x + area.width - W, y: area.y + area.height - H, vy: 0, mode: "stand" };
  let grab = null; // つまんだときの、カーソルとウィンドウ左上の差
  let lastPose = "";
  const floorY = () => area.y + area.height - H; // 足元がタスクバーの上に着く位置
  const sendPose = (pose) => {
    if (pose !== lastPose) {
      win.webContents.send("cmd", { pose });
      process.stderr.write(`[avatar] ${lastPose} -> ${pose} at (${Math.round(body.x)}, ${Math.round(body.y)})\n`);
    }
    lastPose = pose;
  };

  ipcMain.on("hover", (_e, over) => win.setIgnoreMouseEvents(!over, { forward: true }));
  ipcMain.on("drag-start", () => {
    const c = screen.getCursorScreenPoint();
    grab = { dx: c.x - body.x, dy: c.y - body.y };
  });
  ipcMain.on("drag-end", () => {
    grab = null;
    body = { ...body, mode: "fall", vy: 0 };
  });

  // ウィンドウの場所を Python 本体に知らせる（画面を撮るとき、自分の姿を塗りつぶすため）
  let conn = null;
  let sentRect = "";
  let sentAt = 0;
  const reportRect = (now) => {
    if (!conn || conn.destroyed || now - sentAt < RECT_INTERVAL_MS) return;
    const [x, y] = win.getPosition();
    const rect = { x, y, w: W, h: H, scale: screen.getPrimaryDisplay().scaleFactor, visible: win.isVisible() };
    const text = JSON.stringify({ window: rect });
    if (text === sentRect) return;
    conn.write(text + "\n");
    sentRect = text;
    sentAt = now;
  };

  let last = Date.now();
  const ticker = setInterval(() => {
    if (win.isDestroyed()) return; // 終了中（ウィンドウが閉じたあと）は何もしない
    const now = Date.now();
    const dt = Math.min((now - last) / 1000, 0.1);
    last = now;
    if (grab) {
      const c = screen.getCursorScreenPoint();
      body = { x: c.x - grab.dx, y: Math.min(c.y - grab.dy, floorY()), vy: 0, mode: "held" };
    } else {
      body = step(body, dt, floorY()); // 放したら落ちて、タスクバーの上に立つ
    }
    body.x = clampX(body.x, W, area);
    const [wx, wy] = win.getPosition();
    const nx = Math.round(body.x), ny = Math.round(body.y);
    if (wx !== nx || wy !== ny) win.setPosition(nx, ny);
    sendPose(body.mode);
    reportRect(now);
  }, TICK_MS);
  win.on("closed", () => clearInterval(ticker)); // 閉じたら位置の更新を止める

  ipcMain.handle("read-vrm", () => fs.promises.readFile(vrmPath));
  // Mixamo のモーション。決まった名前だけ読む（無ければ null → 手作りの動き）
  ipcMain.handle("read-animation", async (_e, name) => {
    if (!["idle", "fall", "held"].includes(name)) return null;
    try {
      return await fs.promises.readFile(path.join(__dirname, "animations", `${name}.fbx`));
    } catch {
      return null;
    }
  });
  ipcMain.handle("face-options", () => ({ enabled: FACE, camera: CAMERA }));
  ipcMain.handle("read-face-file", async (_e, name) => {
    if (!FACE || !(name in FACE_FILES)) return null;
    try {
      return await fs.promises.readFile(FACE_FILES[name]);
    } catch {
      return null;
    }
  });
  ipcMain.on("log", (_e, message) => process.stderr.write(`[avatar] ${message}\n`));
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

  conn = net.connect(PORT, "127.0.0.1");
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
  // 頭をさわられたら Python 本体に知らせる（決まった名前だけ送る）
  ipcMain.on("touch", (_e, part) => {
    if (part === "head" && !conn.destroyed) conn.write(JSON.stringify({ touch: "head" }) + "\n");
  });
});

app.on("window-all-closed", () => app.quit());
