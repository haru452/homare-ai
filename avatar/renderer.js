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

const vrm = await loadVrm();
const em = vrm.expressionManager;
const spine = vrm.humanoid.getNormalizedBoneNode("spine");
const neck = vrm.humanoid.getNormalizedBoneNode("neck");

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

  // 呼吸と、ゆっくりした首の揺れ
  spine.rotation.x = Math.sin(t * 1.6) * 0.015;
  neck.rotation.y = Math.sin(t * 0.5) * 0.05;
  neck.rotation.z = Math.sin(t * 0.37) * 0.02;

  vrm.update(dt);
  renderer.render(scene, camera);
}
animate();
