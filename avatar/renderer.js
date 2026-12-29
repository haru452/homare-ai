// VRM を表示し、口パク・まばたき・呼吸・表情を動かす。
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { VRMLoaderPlugin, VRMUtils } from "@pixiv/three-vrm";
import { mixamoClip } from "./mixamo.js";
import { faceToHead, blinkFrom, smooth } from "./face.js";
import { readWardrobe, partsFor } from "./wardrobe.js";
import { isTap, onHead, ndcToPixels, HEAD_CENTER_UP, HEAD_RADIUS } from "./touch.js";

// Python から来る感情名 → VRM の表情名（VRM 0.x の joy などは three-vrm で happy などになる）
const EXPRESSIONS = { joy: "happy", angry: "angry", sorrow: "sad", fun: "relaxed", surprised: "surprised" };
const EMOTION_WEIGHT = 0.8; // 口パクと両立させるため最大にはしない

const renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true });
renderer.setClearColor(0x000000, 0);
renderer.setPixelRatio(window.devicePixelRatio);
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.outputColorSpace = THREE.SRGBColorSpace;
document.body.appendChild(renderer.domElement);

const scene = new THREE.Scene();
const light = new THREE.DirectionalLight(0xffffff, Math.PI);
light.position.set(1, 1, 1).normalize();
scene.add(light);
const camera = new THREE.PerspectiveCamera(30, window.innerWidth / window.innerHeight, 0.1, 20);

const state = { mouthTarget: 0, mouth: 0, emotion: "neutral", weights: {}, pose: "stand" };
const FRAME_MS = 1000 / 30; // 30コマ/秒に抑えて軽くする

let flip = 1; // VRM 1.0 は 0.x と骨の向きが逆なので、横と前後のかたむきの符号を変える（-1）
let wardrobe = null; // VRM に入っている服の一覧（無ければ null）

async function loadVrm() {
  const bytes = await window.homare.readVrm();
  const loader = new GLTFLoader();
  loader.register((parser) => new VRMLoaderPlugin(parser));
  const buffer = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength);
  const gltf = await loader.parseAsync(buffer, "");
  const vrm = gltf.userData.vrm;
  VRMUtils.removeUnnecessaryVertices(gltf.scene);
  VRMUtils.rotateVRM0(vrm); // VRM 0.x はカメラと逆を向いているので回す
  scene.add(vrm.scene);
  flip = vrm.meta?.metaVersion === "0" ? 1 : -1;
  wardrobe = readWardrobe(gltf.parser.json);
  if (wardrobe) wear(vrm, wardrobe[0].name);

  // T ポーズの腕を下ろす
  const bone = (name) => vrm.humanoid.getNormalizedBoneNode(name);
  bone("leftUpperArm").rotation.z = 1.2 * flip;
  bone("rightUpperArm").rotation.z = -1.2 * flip;
  bone("leftLowerArm").rotation.z = 0.15 * flip;
  bone("rightLowerArm").rotation.z = -0.15 * flip;

  // 全身を映す（足元をウィンドウの下端に合わせる）
  vrm.scene.updateMatrixWorld(true);
  const box = new THREE.Box3().setFromObject(vrm.scene);
  const height = box.max.y - box.min.y;
  const visible = height * 1.08;
  const distance = visible / 2 / Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
  const center = new THREE.Vector3(0, box.min.y + visible / 2 - height * 0.02, 0);
  camera.position.set(0, center.y, distance);
  camera.lookAt(center);
  camera.updateMatrixWorld(true);
  if (vrm.lookAt) vrm.lookAt.target = camera;
  return vrm;
}

/** 服を着替える。その服の部品だけを見せ、ほかの服の部品は隠す。知らない服なら何もしない。 */
function wear(vrm, name) {
  const parts = wardrobe && partsFor(wardrobe, name);
  if (!parts) return;
  for (const [part, visible] of Object.entries(parts)) {
    const node = vrm.scene.getObjectByName(part);
    if (node) node.visible = visible;
  }
}

function nextBlinkDelay() {
  return 2 + Math.random() * 4;
}

let vrm;
try {
  vrm = await loadVrm();
  if (!vrm || !vrm.expressionManager) throw new Error("VRM の表情データがありません");
} catch (e) {
  window.homare.reportFatal(String(e && e.stack ? e.stack : e));
  throw e;
}
const em = vrm.expressionManager;
{
  const missing = Object.values(EXPRESSIONS).filter((name) => !em.getExpression(name));
  if (missing.length) window.homare.log(`このVRMに無い表情: ${missing.join(", ")}（その気持ちでは顔が変わりません）`);
}
const bone = (name) => vrm.humanoid.getNormalizedBoneNode(name); // 無いボーンは null
const hips = bone("hips");
const spine = bone("spine");
const chest = bone("upperChest") ?? bone("chest");
const neck = bone("neck");
const head = bone("head");
const arms = {
  left: { upper: bone("leftUpperArm"), lower: bone("leftLowerArm"), base: 1.2 * flip, sign: flip },
  right: { upper: bone("rightUpperArm"), lower: bone("rightLowerArm"), base: -1.2 * flip, sign: -flip },
};

// Mixamo のモーション（avatar/animations/*.fbx）。あるものはそれで動かし、無いものは手作りの動き
const mixer = new THREE.AnimationMixer(vrm.scene);
const actions = {};
for (const name of ["idle", "fall", "held"]) {
  const bytes = await window.homare.readAnimation(name);
  if (!bytes) continue;
  try {
    actions[name] = mixer.clipAction(mixamoClip(bytes, vrm));
  } catch (e) {
    console.error(`モーション ${name} を読めませんでした: ${e}`);
  }
}
let currentAction = null;
function updateAction() {
  const want = actions[state.pose === "stand" ? "idle" : state.pose] ?? null;
  if (want === currentAction) return currentAction;
  if (want && currentAction) {
    want.reset().play();
    currentAction.crossFadeTo(want, 0.25, false);
  } else if (want) {
    vrm.humanoid.resetNormalizedPose();
    want.reset().fadeIn(0.25).play();
  } else {
    currentAction.stop();
    vrm.humanoid.resetNormalizedPose(); // 手作りの動きに戻す
  }
  currentAction = want;
  return currentAction;
}

// 配信モードのときだけ、カメラで読んだ自分の顔の動きをまねる（読み取りの部分は必要なときだけ読み込む）
let tracker = null;
const faceOptions = await window.homare.faceOptions();
if (faceOptions.enabled) {
  import("./tracker.js")
    .then((m) => m.startFaceTracking({ camera: faceOptions.camera, log: window.homare.log }))
    .then((t) => (tracker = t))
    .catch((e) => window.homare.log(`顔の読み取りを使えません: ${e && e.message ? e.message : e}（手作りの動きで続けます）`));
}
// w: 顔の動きをどれだけ効かせるか（顔が映ると 1 へ、映らなくなると 0 へゆっくり戻る）
const face = { w: 0, yaw: 0, pitch: 0, roll: 0, blink: 0 };
const FACE_FRESH_MS = 500;
const faceOffset = new THREE.Quaternion();
const faceEuler = new THREE.Euler();

function updateFace(dt) {
  const f = tracker?.latest;
  const fresh = !!f && performance.now() - f.at < FACE_FRESH_MS;
  face.w = smooth(face.w, fresh ? 1 : 0, dt, 4);
  if (!fresh) return;
  const h = faceToHead(f.angles);
  face.yaw = smooth(face.yaw, h.yaw, dt, 15);
  face.pitch = smooth(face.pitch, h.pitch, dt, 15);
  face.roll = smooth(face.roll, h.roll, dt, 15);
  face.blink = blinkFrom(f.blink); // まばたきは速いので、なめらかにしない
}

// 今のポーズ（モーション or 手作り）の上に、顔の向きを足す。首 4割・頭 6割、上体も少しついてくる
function applyFace() {
  if (face.w < 0.01) return;
  const add = (b, share, withPitch = true) => {
    if (!b) return;
    faceEuler.set(withPitch ? flip * face.pitch * share * face.w : 0, face.yaw * share * face.w, flip * face.roll * share * face.w);
    b.quaternion.multiply(faceOffset.setFromEuler(faceEuler));
  };
  add(neck, 0.4);
  add(head, 0.6);
  add(spine, 0.2, false);
}

window.homare.onCmd((cmd) => {
  if (typeof cmd.mouth === "number") state.mouthTarget = cmd.mouth;
  if (typeof cmd.emotion === "string") state.emotion = cmd.emotion;
  if (typeof cmd.pose === "string") state.pose = cmd.pose;
  if (typeof cmd.outfit === "string") wear(vrm, cmd.outfit);
});

// マウスが体の上にあるか（その画素が不透明か）を、描いた直後に1画素だけ読んで調べる
const pointer = { x: -1, y: -1, dirty: false, over: false, dragging: false };
const gl = renderer.getContext();
const pixel = new Uint8Array(4);
window.addEventListener("mousemove", (e) => {
  pointer.x = e.clientX;
  pointer.y = e.clientY;
  pointer.dirty = true;
});
window.addEventListener("mouseleave", () => setOver(false));
let pressed = null; // 押したときの位置と時刻（さわったのか、つまんで動かしたのかを見分ける）
window.addEventListener("mousedown", (e) => {
  if (e.button === 0 && pointer.over) {
    pointer.dragging = true;
    pressed = { x: e.screenX, y: e.screenY, t: performance.now(), head: onHead({ x: e.clientX, y: e.clientY }, headOnScreen()) };
    window.homare.dragStart();
  }
});
window.addEventListener("mouseup", (e) => {
  if (!pointer.dragging) return;
  pointer.dragging = false;
  window.homare.dragEnd();
  if (pressed && pressed.head && isTap(pressed, { x: e.screenX, y: e.screenY, t: performance.now() })) {
    window.homare.touch("head"); // 頭をさわった → Python 側で ほまれ が反応する
  }
  pressed = null;
});

// 画面上の頭の真ん中と半径（px）。頭のボーンが無い VRM なら null
const headPos = new THREE.Vector3();
const headTop = new THREE.Vector3();
function headOnScreen() {
  const head = vrm.humanoid.getRawBoneNode("head"); // 見た目どおりの位置にある、モデル本来のボーン
  if (!head) return null;
  head.getWorldPosition(headPos);
  headPos.y += HEAD_CENTER_UP;
  headTop.copy(headPos);
  headTop.y += HEAD_RADIUS;
  const c = ndcToPixels(headPos.project(camera), window.innerWidth, window.innerHeight);
  const t = ndcToPixels(headTop.project(camera), window.innerWidth, window.innerHeight);
  return { x: c.x, y: c.y, r: Math.hypot(c.x - t.x, c.y - t.y) };
}
function setOver(over) {
  if (over === pointer.over || pointer.dragging) return;
  pointer.over = over;
  window.homare.setHover(over);
  document.body.style.cursor = over ? "grab" : "default";
}
function checkPointer() {
  if (!pointer.dirty) return;
  pointer.dirty = false;
  const dpr = window.devicePixelRatio;
  const px = Math.floor(pointer.x * dpr);
  const py = Math.floor((window.innerHeight - pointer.y) * dpr);
  gl.readPixels(px, py, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixel);
  setOver(pixel[3] > 20);
}

const legs = {
  left: { upper: bone("leftUpperLeg"), lower: bone("leftLowerLeg"), phase: 0 },
  right: { upper: bone("rightUpperLeg"), lower: bone("rightLowerLeg"), phase: Math.PI },
};

// ポーズ: held（つままれて足ぶらぶら）/ fall（腕を上げて落ちる）/ stand（ふつう）
function applyPose(t) {
  const held = state.pose === "held";
  const fall = state.pose === "fall";
  for (const leg of Object.values(legs)) {
    const swing = held ? Math.sin(t * 6 + leg.phase) * 0.35 : 0;
    if (leg.upper) leg.upper.rotation.x = swing - (fall ? 0.2 : 0);
    if (leg.lower) leg.lower.rotation.x = held ? 0.3 + Math.max(0, swing) : fall ? 0.4 : 0;
  }
  return held ? 0.6 : fall ? -0.5 : 1.2; // 腕の下ろし具合（小さいほど上がる）
}

const timer = new THREE.Timer();
let blinkIn = nextBlinkDelay();
let blinkT = -1;

let lastFrame = 0;
function animate(now) {
  requestAnimationFrame(animate);
  if (now - lastFrame < FRAME_MS) return;
  lastFrame = now;
  timer.update();
  const dt = Math.min(timer.getDelta(), 0.1);
  const t = timer.getElapsed();

  // 口: 開くときは速く、閉じるときは少しゆっくり
  const k = state.mouthTarget > state.mouth ? 0.6 : 0.25;
  state.mouth += (state.mouthTarget - state.mouth) * k;
  em.setValue("aa", state.mouth);

  // まばたき: 顔が映っているあいだは自分のまばたきをまねる。それ以外は0.15秒の自動まばたき
  updateFace(dt);
  if (face.w > 0.5) {
    em.setValue("blink", face.blink);
    blinkT = -1;
  } else if (blinkT < 0) {
    em.setValue("blink", 0); // 顔が映らなくなったとき、目を閉じたまま止まらないように
  }
  blinkIn -= dt;
  if (blinkIn <= 0 && blinkT < 0 && face.w <= 0.5) blinkT = 0;
  if (blinkT >= 0) {
    blinkT += dt;
    const p = blinkT / 0.15;
    em.setValue("blink", p < 1 ? Math.sin(p * Math.PI) : 0);
    if (p >= 1) {
      blinkT = -1;
      blinkIn = nextBlinkDelay();
    }
  }

  // 表情: 指定されたものを 0.8 へ、ほかは 0 へ、なめらかに
  for (const [emotion, name] of Object.entries(EXPRESSIONS)) {
    if (!em.getExpression(name)) continue; // そのVRMに無い表情（VRM 0.x の surprised など）は飛ばす
    const target = state.emotion === emotion ? EMOTION_WEIGHT : 0;
    const w = state.weights[name] ?? 0;
    state.weights[name] = w + (target - w) * Math.min(1, dt * 10);
    em.setValue(name, state.weights[name]);
  }

  const clip = updateAction();
  if (clip) mixer.update(dt);
  else proceduralPose(t);
  applyFace();

  vrm.update(dt);
  renderer.render(scene, camera);
  checkPointer();
}

// モーションのファイルが無いときの、手作りの動き
function proceduralPose(t) {
  // 前のフレームで足した顔の向きが残らないよう、首まわりを毎回まっすぐに戻してから動かす
  for (const b of [spine, neck, head]) if (b) b.rotation.set(0, 0, 0);
  // 顔の動きをまねているあいだは、勝手なきょろきょろを弱める
  const free = 1 - face.w;
  // アイドル中も棒立ちにならないよう、いくつかの周期の違う揺れを重ねる
  const sway = Math.sin(t * 0.8);
  if (hips) hips.rotation.z = sway * 0.025; // 体重を左右にゆっくり移す
  if (spine) {
    spine.rotation.z = -sway * 0.02; // 腰の傾きを上体で打ち消して自然に
    spine.rotation.x = Math.sin(t * 1.6) * 0.015; // 呼吸
  }
  if (chest) chest.rotation.y = Math.sin(t * 0.55) * 0.04; // 上体を少しひねる
  if (neck) {
    neck.rotation.y = free * (Math.sin(t * 0.45) * 0.08 + Math.sin(t * 1.3) * 0.02); // きょろきょろ
    neck.rotation.z = free * Math.sin(t * 0.37) * 0.04; // 首をかしげる
  }
  if (head) head.rotation.x = Math.sin(t * 0.9) * 0.02 + state.mouth * 0.06; // 話すとうなずくように
  const armDown = applyPose(t);
  for (const arm of Object.values(arms)) {
    const swing = Math.sin(t * 0.8 + (arm.sign > 0 ? 0 : Math.PI)) * 0.04;
    if (arm.upper) arm.upper.rotation.z = arm.sign * (armDown + swing);
    if (arm.lower) arm.lower.rotation.z = arm.sign * (0.15 + Math.abs(swing));
  }
}
requestAnimationFrame(animate);
