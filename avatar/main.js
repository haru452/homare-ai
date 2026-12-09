// ほまれのデスクトップアバター: 透明・最前面・クリック素通しのウィンドウを右下に出す。
// Python 本体と 127.0.0.1 の TCP でつながり、JSON を1行ずつ受け取って画面（renderer）に渡す。
// （Windows の Electron は標準入力を読めないため TCP を使う）
const { app, BrowserWindow, screen, ipcMain } = require("electron");
const fs = require("fs");
const path = require("path");
const net = require("net");
const readline = require("readline");
const { step, clampX, walkStep, chooseWalk } = require("./motion.js");

function arg(name, fallback) {
  const i = process.argv.indexOf(`--${name}`);
  return i >= 0 ? process.argv[i + 1] : fallback;
}

const vrmPath = arg("vrm");
const W = parseInt(arg("width", "360"), 10);
const H = parseInt(arg("height", "600"), 10);
const PORT = parseInt(arg("port", "0"), 10);
const TICK_MS = 16;
const TALK_HOLD_MS = 1500; // 口が動いてからこの間は「話している」とみなして歩かない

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
  // ふだんはクリックを後ろのウィンドウへ通す。マウスの動きだけは画面側に届け、体の上かどうかを調べる
  win.setIgnoreMouseEvents(true, { forward: true });

  // 位置と動き: mode は stand（立つ）/ held（つままれている）/ fall（落ちている）
  let body = { x: area.x + area.width - W, y: area.y + area.height - H, vy: 0, mode: "stand" };
  let grab = null; // つまんだときの、カーソルとウィンドウ左上の差
  let lastPose = "";
  let lastTalk = 0;
  let visible = true;
  let nextThink = Date.now() + 5000; // 次に「歩こうかな」と考える時刻
  const floorY = () => area.y + area.height - H; // 足元がタスクバーの上に着く位置
  const sendPose = (mode) => {
    const dir = mode === "walk" ? Math.sign(body.targetX - body.x) || 1 : 0;
    const pose = `${mode}:${dir}`;
    if (pose !== lastPose) {
      win.webContents.send("cmd", { pose: mode, dir });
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

  let last = Date.now();
  setInterval(() => {
    const now = Date.now();
    const dt = Math.min((now - last) / 1000, 0.1);
    last = now;
    const talking = now - lastTalk < TALK_HOLD_MS;
    if (grab) {
      const c = screen.getCursorScreenPoint();
      body = { x: c.x - grab.dx, y: Math.min(c.y - grab.dy, floorY()), vy: 0, mode: "held" };
    } else if (body.mode === "walk") {
      body = talking ? { ...body, mode: "stand" } : walkStep(body, dt, floorY()); // 話すときは立ち止まる
    } else {
      body = step(body, dt, floorY());
      if (body.mode === "stand" && !talking && visible && now >= nextThink) {
        nextThink = now + 4000 + Math.random() * 6000;
        const target = chooseWalk(body, W, area);
        if (target !== null) body = { ...body, mode: "walk", targetX: target };
      }
    }
    body.x = clampX(body.x, W, area);
    const [wx, wy] = win.getPosition();
    const nx = Math.round(body.x), ny = Math.round(body.y);
    if (wx !== nx || wy !== ny) win.setPosition(nx, ny);
    sendPose(body.mode);
  }, TICK_MS);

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
      visible = cmd.visible;
      if (cmd.visible) win.showInactive();
      else win.hide();
    }
    if (typeof cmd.mouth === "number" && cmd.mouth > 0.05) lastTalk = Date.now();
    win.webContents.send("cmd", cmd);
  });
  rl.on("close", () => app.quit()); // Python 本体が終わったら（接続が切れたら）一緒に終わる
});

app.on("window-all-closed", () => app.quit());
