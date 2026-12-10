// カメラ（スマホの「接続されたカメラ」など）の映像から、顔の向きとまばたきを読み取り続ける。
// 映像はこのウィンドウの中で読むだけで、保存も送信もしない。
import { FaceLandmarker } from "@mediapipe/tasks-vision";
import { matrixToAngles } from "./face.js";

const LOADER = "./node_modules/@mediapipe/tasks-vision/wasm/vision_wasm_internal.js";
const RETRY_MS = 5000; // カメラが無い・切れたとき、つながるまでこの間隔で試し続ける

async function createLandmarker() {
  const [wasm, model] = await Promise.all([window.homare.readFaceFile("wasm"), window.homare.readFaceFile("model")]);
  if (!wasm || !model) {
    throw new Error("顔のモデルがありません。avatar フォルダで npm install を実行してください");
  }
  // file:// は fetch で読めないので、本体側で読んだバイト列を blob の URL にして渡す
  const wasmBinaryPath = URL.createObjectURL(new Blob([wasm], { type: "application/wasm" }));
  const options = (delegate) => ({
    baseOptions: { modelAssetBuffer: new Uint8Array(model), delegate },
    runningMode: "VIDEO",
    numFaces: 1,
    outputFaceBlendshapes: true,
    outputFacialTransformationMatrixes: true,
  });
  const fileset = { wasmLoaderPath: LOADER, wasmBinaryPath };
  try {
    return await FaceLandmarker.createFromOptions(fileset, options("GPU"));
  } catch {
    return await FaceLandmarker.createFromOptions(fileset, options("CPU")); // GPU が使えない PC 向け
  }
}

/** camera: 名前の一部（例 "Pixel"）。null なら最初に見つかったカメラ。 */
async function openCamera(camera) {
  let stream = await navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480 } });
  if (!camera) return stream;
  const devices = await navigator.mediaDevices.enumerateDevices();
  const want = devices.find((d) => d.kind === "videoinput" && d.label.toLowerCase().includes(camera.toLowerCase()));
  if (!want) {
    const names = devices.filter((d) => d.kind === "videoinput").map((d) => d.label).join(", ");
    stream.getTracks().forEach((t) => t.stop());
    throw new Error(`名前に「${camera}」を含むカメラがありません（見つかったカメラ: ${names || "なし"}）`);
  }
  if (stream.getVideoTracks()[0].getSettings().deviceId === want.deviceId) return stream;
  stream.getTracks().forEach((t) => t.stop());
  stream = await navigator.mediaDevices.getUserMedia({ video: { deviceId: { exact: want.deviceId }, width: 640, height: 480 } });
  return stream;
}

function score(categories, name) {
  return categories.find((c) => c.categoryName === name)?.score ?? 0;
}

/**
 * 読み取りを始める。戻り値の latest に最新の結果 { angles, blink, at } が入る（顔が映っていなければ更新されない）。
 */
export async function startFaceTracking({ camera, log }) {
  const landmarker = await createLandmarker();
  log("顔の読み取りの準備ができました");
  const tracker = { latest: null };
  const video = document.createElement("video");
  video.muted = true;
  video.playsInline = true;
  let lastError = "";

  const detect = () => {
    if (!video.srcObject) return;
    if (video.readyState >= 2) {
      const r = landmarker.detectForVideo(video, performance.now());
      const m = r.facialTransformationMatrixes?.[0];
      const shapes = r.faceBlendshapes?.[0]?.categories;
      if (m && shapes) {
        tracker.latest = {
          angles: matrixToAngles(m.data),
          blink: Math.max(score(shapes, "eyeBlinkLeft"), score(shapes, "eyeBlinkRight")),
          at: performance.now(),
        };
      }
    }
    video.requestVideoFrameCallback(detect);
  };

  const connect = async () => {
    try {
      const stream = await openCamera(camera);
      const track = stream.getVideoTracks()[0];
      log(`カメラにつながりました: ${track.label}`);
      lastError = "";
      track.addEventListener("ended", () => {
        log("カメラが切れました。つながるまで待ちます");
        video.srcObject = null;
        setTimeout(connect, RETRY_MS);
      });
      video.srcObject = stream;
      await video.play();
      video.requestVideoFrameCallback(detect);
    } catch (e) {
      const message = e && e.name === "NotFoundError" ? "カメラが見つかりません" : String(e && e.message ? e.message : e);
      if (message !== lastError) log(`${message}。つながるまで待ちます（それまでは手作りの動き）`);
      lastError = message;
      setTimeout(connect, RETRY_MS);
    }
  };
  connect();
  return tracker;
}
