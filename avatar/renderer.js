// VRM を表示し、口パク・まばたき・呼吸・表情を動かす。
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { VRMLoaderPlugin, VRMUtils } from "@pixiv/three-vrm";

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

const state = { mouthTarget: 0, mouth: 0, emotion: "neutral", weights: {} };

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

  // 胸から上を映す
  vrm.scene.updateMatrixWorld(true);
  const head = bone("head").getWorldPosition(new THREE.Vector3());
  const center = new THREE.Vector3(0, head.y - 0.1, 0);
  camera.position.set(0, center.y, 1.25);
  camera.lookAt(center);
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

window.homare.onCmd((cmd) => {
  if (typeof cmd.mouth === "number") state.mouthTarget = cmd.mouth;
  if (typeof cmd.emotion === "string") state.emotion = cmd.emotion;
});

const timer = new THREE.Timer();
let blinkIn = nextBlinkDelay();
let blinkT = -1;

function animate() {
  requestAnimationFrame(animate);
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
  for (const arm of Object.values(arms)) {
    const swing = Math.sin(t * 0.8 + (arm.sign > 0 ? 0 : Math.PI)) * 0.04;
    if (arm.upper) arm.upper.rotation.z = arm.base + arm.sign * swing;
    if (arm.lower) arm.lower.rotation.z = arm.sign * (0.15 + Math.abs(swing));
  }

  vrm.update(dt);
  renderer.render(scene, camera);
}
animate();
