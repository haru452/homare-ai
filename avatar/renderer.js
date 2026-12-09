// VRM を表示し、口パク・まばたき・呼吸・表情を動かす。
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { VRMLoaderPlugin, VRMUtils } from "@pixiv/three-vrm";
import { mixamoClip } from "./mixamo.js";

// Python から来る感情名 → VRM の表情名（VRM 0.x の joy などは three-vrm で happy などになる）
const EXPRESSIONS = { joy: "happy", angry: "angry", sorrow: "sad", fun: "relaxed" };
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

const state = { mouthTarget: 0, mouth: 0, emotion: "neutral", weights: {}, pose: "stand", dir: 0, facing: 0 };
const FRAME_MS = 1000 / 30; // 30コマ/秒に抑えて軽くする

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

  // T ポーズの腕を下ろす
  const bone = (name) => vrm.humanoid.getNormalizedBoneNode(name);
  bone("leftUpperArm").rotation.z = 1.2;
  bone("rightUpperArm").rotation.z = -1.2;
  bone("leftLowerArm").rotation.z = 0.15;
  bone("rightLowerArm").rotation.z = -0.15;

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
  // ウィンドウ下端から腰までの高さ（px）。座るときに、腰がちょうどふちに来るように使う
  const hip = bone("hips").getWorldPosition(new THREE.Vector3()).project(camera);
  window.homare.setMetrics({ hipPx: ((hip.y + 1) / 2) * window.innerHeight });
  if (vrm.lookAt) vrm.lookAt.target = camera;
  return vrm;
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
const bone = (name) => vrm.humanoid.getNormalizedBoneNode(name); // 無いボーンは null
const hips = bone("hips");
const spine = bone("spine");
const chest = bone("upperChest") ?? bone("chest");
const neck = bone("neck");
const head = bone("head");
const arms = {
  left: { upper: bone("leftUpperArm"), lower: bone("leftLowerArm"), base: 1.2, sign: 1 },
  right: { upper: bone("rightUpperArm"), lower: bone("rightLowerArm"), base: -1.2, sign: -1 },
};

// Mixamo のモーション（avatar/animations/*.fbx）。あるものはそれで動かし、無いものは手作りの動き
const mixer = new THREE.AnimationMixer(vrm.scene);
const actions = {};
for (const name of ["walk", "idle", "sit", "fall", "held"]) {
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

window.homare.onCmd((cmd) => {
  if (typeof cmd.mouth === "number") state.mouthTarget = cmd.mouth;
  if (typeof cmd.emotion === "string") state.emotion = cmd.emotion;
  if (typeof cmd.pose === "string") state.pose = cmd.pose;
  if (typeof cmd.dir === "number") state.dir = cmd.dir;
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
window.addEventListener("mousedown", (e) => {
  if (e.button === 0 && pointer.over) {
    pointer.dragging = true;
    window.homare.dragStart();
  }
});
window.addEventListener("mouseup", () => {
  if (!pointer.dragging) return;
  pointer.dragging = false;
  window.homare.dragEnd();
});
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

// ポーズ: held（つままれて足ぶらぶら）/ fall（腕を上げて落ちる）/ walk（歩く）/ stand（ふつう）
function applyPose(t, dt) {
  const held = state.pose === "held";
  const fall = state.pose === "fall";
  const walk = state.pose === "walk";
  const sit = state.pose === "sit";
  for (const leg of Object.values(legs)) {
    let swing = 0;
    if (held) swing = Math.sin(t * 6 + leg.phase) * 0.35;
    if (walk) swing = Math.sin(t * 7 + leg.phase) * 0.45;
    let thigh = swing - (fall ? 0.2 : 0);
    if (sit) thigh = -1.45; // 太ももを前へ（ふちに腰かける）
    if (leg.upper) leg.upper.rotation.x = thigh;
    let knee = 0;
    if (held) knee = 0.3 + Math.max(0, swing);
    if (fall) knee = 0.4;
    if (walk) knee = Math.max(0, swing) * 1.2; // 後ろに振った足のひざを曲げる
    if (sit) knee = 1.35 + Math.sin(t * 2.5 + leg.phase) * 0.25; // すねを下ろして、足をぶらぶら
    if (leg.lower) leg.lower.rotation.x = knee;
  }
  for (const arm of Object.values(arms)) {
    if (arm.upper) arm.upper.rotation.x = walk ? -Math.sin(t * 7 + (arm.sign > 0 ? 0 : Math.PI)) * 0.35 : 0;
  }
  return held ? 0.6 : fall ? -0.5 : sit ? 1.0 : 1.2; // 腕の下ろし具合（小さいほど上がる）
}

// 歩く方向へ体を向ける（真横だと顔が見えないので少し手前を向く）
function applyFacing(dt) {
  const targetFacing = state.pose === "walk" ? state.dir * 1.1 : 0;
  state.facing += (targetFacing - state.facing) * Math.min(1, dt * 6);
  vrm.scene.rotation.y = Math.PI + state.facing; // rotateVRM0 済みの向き（π）が正面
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

  // まばたき（0.15秒）
  blinkIn -= dt;
  if (blinkIn <= 0 && blinkT < 0) blinkT = 0;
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
    const target = state.emotion === emotion ? EMOTION_WEIGHT : 0;
    const w = state.weights[name] ?? 0;
    state.weights[name] = w + (target - w) * Math.min(1, dt * 10);
    em.setValue(name, state.weights[name]);
  }

  applyFacing(dt);
  const clip = updateAction();
  if (clip) mixer.update(dt);
  else proceduralPose(t, dt);

  vrm.update(dt);
  renderer.render(scene, camera);
  checkPointer();
}

// モーションのファイルが無いときの、手作りの動き
function proceduralPose(t, dt) {
  // アイドル中も棒立ちにならないよう、いくつかの周期の違う揺れを重ねる
  const sway = Math.sin(t * 0.8);
  if (hips) hips.rotation.z = sway * 0.025; // 体重を左右にゆっくり移す
  if (spine) {
    spine.rotation.z = -sway * 0.02; // 腰の傾きを上体で打ち消して自然に
    spine.rotation.x = Math.sin(t * 1.6) * 0.015; // 呼吸
  }
  if (chest) chest.rotation.y = Math.sin(t * 0.55) * 0.04; // 上体を少しひねる
  if (neck) {
    neck.rotation.y = Math.sin(t * 0.45) * 0.08 + Math.sin(t * 1.3) * 0.02; // きょろきょろ
    neck.rotation.z = Math.sin(t * 0.37) * 0.04; // 首をかしげる
  }
  if (head) head.rotation.x = Math.sin(t * 0.9) * 0.02 + state.mouth * 0.06; // 話すとうなずくように
  const armDown = applyPose(t, dt);
  for (const arm of Object.values(arms)) {
    const swing = Math.sin(t * 0.8 + (arm.sign > 0 ? 0 : Math.PI)) * 0.04;
    if (arm.upper) arm.upper.rotation.z = arm.sign * (armDown + swing);
    if (arm.lower) arm.lower.rotation.z = arm.sign * (0.15 + Math.abs(swing));
  }
}
requestAnimationFrame(animate);
