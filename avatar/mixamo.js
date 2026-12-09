// Mixamo のモーション（FBX）を VRM の体に当てはめる。three-vrm の公式サンプル
// （examples/humanoidAnimation/loadMixamoAnimation.js）と同じ考え方で、骨の名前を対応させ、
// Mixamo の骨の「元の向き」を打ち消してから VRM の正規化された骨に乗せる。
import * as THREE from "three";
import { FBXLoader } from "three/addons/loaders/FBXLoader.js";

const MIXAMO_TO_VRM = {
  mixamorigHips: "hips",
  mixamorigSpine: "spine",
  mixamorigSpine1: "chest",
  mixamorigSpine2: "upperChest",
  mixamorigNeck: "neck",
  mixamorigHead: "head",
  mixamorigLeftShoulder: "leftShoulder",
  mixamorigLeftArm: "leftUpperArm",
  mixamorigLeftForeArm: "leftLowerArm",
  mixamorigLeftHand: "leftHand",
  mixamorigRightShoulder: "rightShoulder",
  mixamorigRightArm: "rightUpperArm",
  mixamorigRightForeArm: "rightLowerArm",
  mixamorigRightHand: "rightHand",
  mixamorigLeftUpLeg: "leftUpperLeg",
  mixamorigLeftLeg: "leftLowerLeg",
  mixamorigLeftFoot: "leftFoot",
  mixamorigLeftToeBase: "leftToes",
  mixamorigRightUpLeg: "rightUpperLeg",
  mixamorigRightLeg: "rightLowerLeg",
  mixamorigRightFoot: "rightFoot",
  mixamorigRightToeBase: "rightToes",
  mixamorigLeftHandThumb1: "leftThumbMetacarpal",
  mixamorigLeftHandThumb2: "leftThumbProximal",
  mixamorigLeftHandThumb3: "leftThumbDistal",
  mixamorigLeftHandIndex1: "leftIndexProximal",
  mixamorigLeftHandIndex2: "leftIndexIntermediate",
  mixamorigLeftHandIndex3: "leftIndexDistal",
  mixamorigLeftHandMiddle1: "leftMiddleProximal",
  mixamorigLeftHandMiddle2: "leftMiddleIntermediate",
  mixamorigLeftHandMiddle3: "leftMiddleDistal",
  mixamorigLeftHandRing1: "leftRingProximal",
  mixamorigLeftHandRing2: "leftRingIntermediate",
  mixamorigLeftHandRing3: "leftRingDistal",
  mixamorigLeftHandPinky1: "leftLittleProximal",
  mixamorigLeftHandPinky2: "leftLittleIntermediate",
  mixamorigLeftHandPinky3: "leftLittleDistal",
  mixamorigRightHandThumb1: "rightThumbMetacarpal",
  mixamorigRightHandThumb2: "rightThumbProximal",
  mixamorigRightHandThumb3: "rightThumbDistal",
  mixamorigRightHandIndex1: "rightIndexProximal",
  mixamorigRightHandIndex2: "rightIndexIntermediate",
  mixamorigRightHandIndex3: "rightIndexDistal",
  mixamorigRightHandMiddle1: "rightMiddleProximal",
  mixamorigRightHandMiddle2: "rightMiddleIntermediate",
  mixamorigRightHandMiddle3: "rightMiddleDistal",
  mixamorigRightHandRing1: "rightRingProximal",
  mixamorigRightHandRing2: "rightRingIntermediate",
  mixamorigRightHandRing3: "rightRingDistal",
  mixamorigRightHandPinky1: "rightLittleProximal",
  mixamorigRightHandPinky2: "rightLittleIntermediate",
  mixamorigRightHandPinky3: "rightLittleDistal",
};

/** FBX のバイト列から、この VRM 用のアニメーションを作る。腰の上下移動以外の位置の動きは捨てる。 */
export function mixamoClip(bytes, vrm) {
  const buffer = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength);
  const asset = new FBXLoader().parse(buffer, "");
  const clip = THREE.AnimationClip.findByName(asset.animations, "mixamo.com") ?? asset.animations[0];
  if (!clip) throw new Error("FBX にアニメーションがありません");

  const restInverse = new THREE.Quaternion();
  const parentRest = new THREE.Quaternion();
  const q = new THREE.Quaternion();
  const v = new THREE.Vector3();
  const isVrm0 = vrm.meta?.metaVersion === "0";

  const motionHipsHeight = asset.getObjectByName("mixamorigHips").position.y;
  const vrmHipsHeight = Math.abs(
    vrm.humanoid.getNormalizedBoneNode("hips").getWorldPosition(v).y - vrm.scene.getWorldPosition(new THREE.Vector3()).y,
  );
  const hipsScale = vrmHipsHeight / motionHipsHeight;

  const tracks = [];
  for (const track of clip.tracks) {
    const [rigName, property] = track.name.split(".");
    const vrmNode = vrm.humanoid.getNormalizedBoneNode(MIXAMO_TO_VRM[rigName]);
    const rigNode = asset.getObjectByName(rigName);
    if (!vrmNode || !rigNode) continue;
    rigNode.getWorldQuaternion(restInverse).invert();
    rigNode.parent.getWorldQuaternion(parentRest);

    if (track instanceof THREE.QuaternionKeyframeTrack) {
      const values = track.values.slice();
      for (let i = 0; i < values.length; i += 4) {
        q.fromArray(values, i).premultiply(parentRest).multiply(restInverse).toArray(values, i);
      }
      // VRM 0.x は向きが逆なので、x と z の成分を反転する
      const fixed = values.map((x, i) => (isVrm0 && i % 2 === 0 ? -x : x));
      tracks.push(new THREE.QuaternionKeyframeTrack(`${vrmNode.name}.${property}`, track.times, fixed));
    } else if (track instanceof THREE.VectorKeyframeTrack && rigName === "mixamorigHips") {
      // 位置は腰だけ。横・前後の移動は消して（移動はウィンドウごとで行う）、上下の揺れだけ残す
      const base = track.values[1];
      const fixed = track.values.map((x, i) => (i % 3 === 1 ? (x - base) * hipsScale : 0));
      for (let i = 1; i < fixed.length; i += 3) fixed[i] += vrmNode.position.y;
      tracks.push(new THREE.VectorKeyframeTrack(`${vrmNode.name}.${property}`, track.times, fixed));
    }
  }
  return new THREE.AnimationClip("vrmAnimation", clip.duration, tracks);
}
