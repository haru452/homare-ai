// 顔の読み取りに使う MediaPipe のモデル（約4MB, Apache-2.0）を models/ に取ってくる。npm install のあとに自動で走る。
const fs = require("fs");
const https = require("https");
const path = require("path");

const URL =
  "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task";
const dest = path.join(__dirname, "models", "face_landmarker.task");

if (fs.existsSync(dest)) process.exit(0);
fs.mkdirSync(path.dirname(dest), { recursive: true });
const tmp = `${dest}.part`;
https
  .get(URL, (res) => {
    if (res.statusCode !== 200) {
      console.error(`顔のモデルを取得できませんでした (HTTP ${res.statusCode})。顔の読み取り無しで動きます。`);
      res.resume();
      return;
    }
    const out = fs.createWriteStream(tmp);
    res.pipe(out);
    out.on("finish", () => out.close(() => fs.renameSync(tmp, dest)));
  })
  .on("error", (e) => console.error(`顔のモデルを取得できませんでした: ${e.message}。顔の読み取り無しで動きます。`));
