import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import mascotUrl from "../assets/landing/fitto-v2.glb?url";

const smooth = (a, b, value) => THREE.MathUtils.smoothstep(value, a, b);

function growSprout(stem) {
  const curve = new THREE.QuadraticBezierCurve3(
    new THREE.Vector3(-0.1, 0, 0),
    new THREE.Vector3(-0.01, 0.14, 0),
    new THREE.Vector3(-0.05, 0.28, 0),
  );
  const stemMaterial = new THREE.MeshStandardMaterial({ color: 0x67ad45 });
  const bud = new THREE.Mesh(
    new THREE.SphereGeometry(0.047, 16, 12),
    stemMaterial,
  );
  bud.position.copy(curve.v2);
  stem.add(bud);
  stem.add(
    new THREE.Mesh(new THREE.TubeGeometry(curve, 12, 0.046, 12), stemMaterial),
  );
  const material = new THREE.MeshStandardMaterial({
    vertexColors: true,
    roughness: 0.48,
  });
  return [-1, 1].map((side) => {
    // Weld the sphere seam so the rounded rim stays smooth during bending.
    const segments = 64,
      rows = 32;
    const geometry = new THREE.SphereGeometry(1, segments, rows);
    geometry.setIndex(
      Array.from(geometry.index.array, (index) => {
        const column = index % (segments + 1);
        const row = (index - column) / (segments + 1);
        return row === 0 || row === rows || column === segments
          ? index - column
          : index;
      }),
    );
    const points = geometry.attributes.position;
    const colors = [];
    const base = new THREE.Color(side < 0 ? 0x489c32 : 0x379842);
    const tip = new THREE.Color(side < 0 ? 0xabe550 : 0x8bd84c);
    const vein = new THREE.Color(0xd2f78a);
    for (let i = 0; i < points.count; i++) {
      const t = (points.getY(i) + 1) / 2;
      const radius = Math.max(0.0001, 2 * Math.sqrt(t * (1 - t)));
      const v = -points.getX(i) / radius;
      const depth = points.getZ(i) / radius;
      const arch = Math.sin(Math.PI * t);
      const width = Math.pow(arch, 0.68) * (0.2 + 0.1 * t);
      const ridge = depth > 0 ? Math.exp(-110 * v * v) * (1 - t) : 0;
      points.setXYZ(
        i,
        t * (side < 0 ? 0.92 : 0.79),
        width * v + 0.12 * arch,
        width * (0.52 * depth + 0.22 * v + 0.09 * ridge) + 0.065 * arch,
      );
      const color = base
        .clone()
        .lerp(tip, t)
        .multiplyScalar(0.93 + 0.12 * v + 0.08 * depth);
      color.lerp(vein, 0.85 * ridge);
      colors.push(color.r, color.g, color.b);
    }
    geometry.setAttribute("color", new THREE.Float32BufferAttribute(colors, 3));
    geometry.computeVertexNormals();
    const blade = new THREE.Mesh(geometry, material);
    blade.position.copy(curve.v2);
    blade.scale.x = side;
    stem.add(blade);
    return { blade, side, rest: points.array.slice(), points };
  });
}

function prepareRig(model) {
  const body = model.getObjectByName("Body");
  const face = model.getObjectByName("Face");
  const core = model.getObjectByName("Core");
  if (!body?.isSkinnedMesh || !face || !core)
    throw new Error("Incomplete Fitto rig");
  const neck = new THREE.Bone();
  neck.name = "Landing neck";
  neck.position.set(0, 1.1, 0);
  core.add(neck);
  const sprout = new THREE.Bone();
  sprout.name = "Landing sprout";
  sprout.position.set(0.1, 1.05, 0);
  neck.add(sprout);
  const leaves = growSprout(sprout);

  const facePivot = new THREE.Group();
  facePivot.position.copy(neck.position);
  model.add(facePivot);
  facePivot.add(face);
  face.position.y = -neck.position.y;

  const bones = [...body.skeleton.bones, neck, sprout];
  const inverses = body.skeleton.boneInverses.map((m) => m.clone());
  inverses.push(
    new THREE.Matrix4().makeTranslation(0, -1.1, 0),
    new THREE.Matrix4().makeTranslation(-0.1, -2.15, 0),
  );
  const positions = body.geometry.attributes.position;
  const joints = body.geometry.attributes.skinIndex;
  const weights = body.geometry.attributes.skinWeight;
  const colors = body.geometry.attributes.color;
  const bodyColor = new THREE.Color(0x8ac8ef);
  for (let i = 0; i < positions.count; i++) {
    const y = positions.getY(i);
    const x = positions.getX(i);
    const side = Math.sign(x);
    // The source sculpt has one foot in front of the other even at phase zero.
    // Bring both heels onto one plane, blending out before the hips.
    // Scale around the midline so inner vertices never cross into the other foot.
    const lowerLeg = 1 - smooth(0.14, 0.5, y);
    const foot = lowerLeg * smooth(0, 0.28, Math.abs(x));
    positions.setXYZ(
      i,
      x * (1 - 0.2 * lowerLeg),
      y - (side < 0 ? 0.008 : 0) * foot,
      positions.getZ(i) + (side < 0 ? -0.17 : 0.187) * foot,
    );
    // Close the crown under the new stem without changing the source asset.
    if (y > 2.12) {
      const taper = 1 - smooth(2.12, 2.29, y);
      const z = positions.getZ(i);
      positions.setXYZ(
        i,
        x * taper,
        2.24 - 0.7 * (x * x + z * z) * taper * taper,
        z * taper,
      );
    }
    colors.setXYZ(i, bodyColor.r, bodyColor.g, bodyColor.b);
    const headWeight = smooth(1.08, 1.37, y);
    const joint = joints.getY(i);
    const oldLimb =
      weights.getY(i) *
      (joint === 3 || joint === 4
        ? smooth(0.06, 0.2, Math.abs(positions.getX(i)))
        : 1);
    const oldRoot = 1 - oldLimb;
    joints.setZ(i, bones.length - 2);
    joints.setW(i, bones.length - 1);
    weights.setXYZW(
      i,
      oldRoot * (1 - headWeight),
      oldLimb * (1 - headWeight),
      headWeight,
      0,
    );
  }
  joints.needsUpdate = true;
  weights.needsUpdate = true;
  colors.needsUpdate = true;
  positions.needsUpdate = true;
  body.geometry.computeVertexNormals();
  const previousSkeleton = body.skeleton;
  body.bind(new THREE.Skeleton(bones, inverses), body.bindMatrix);
  previousSkeleton.dispose();
  body.frustumCulled = false;
  face.frustumCulled = false;
  model.traverse((node) => {
    if (!node.isMesh) return;
    node.material.roughness = 0.76;
    node.material.metalness = 0;
    node.material.envMapIntensity = 0.65;
  });
  return {
    neck,
    sprout,
    leaves,
    facePivot,
    limbs: [-1, 1].map((side) => ({
      side,
      arm:
        model.getObjectByName(side < 0 ? "Left_arm" : "Right_arm") ||
        model.getObjectByName(side < 0 ? "Left arm" : "Right arm"),
      leg:
        model.getObjectByName(side < 0 ? "Left_leg" : "Right_leg") ||
        model.getObjectByName(side < 0 ? "Left leg" : "Right leg"),
    })),
  };
}

export async function createMascotScene(canvas) {
  const context = canvas.getContext("webgl2", {
    alpha: true,
    antialias: true,
    powerPreference: "low-power",
  });
  if (!context) throw new Error("WebGL2 unavailable; show static mascot");
  const gltf = await new GLTFLoader().loadAsync(mascotUrl);
  const model = gltf.scene.getObjectByName("Fitto");
  if (!model) throw new Error("Missing Fitto model");
  const rig = prepareRig(model);
  const renderer = new THREE.WebGLRenderer({
    canvas,
    context,
    alpha: true,
    antialias: true,
    powerPreference: "low-power",
  });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75));
  renderer.setClearColor(0x000000, 0);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 0.96;
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(29, 1, 0.1, 40);
  camera.position.set(0, 4.105, 6.65);
  camera.lookAt(0, 1.55, 0);
  const pmrem = new THREE.PMREMGenerator(renderer);
  const room = new RoomEnvironment();
  const environment = pmrem.fromScene(room, 0.06);
  scene.environment = environment.texture;
  scene.environmentIntensity = 0.5;
  room.dispose();
  pmrem.dispose();
  scene.add(new THREE.HemisphereLight(0xffffff, 0x869eaf, 1.5));
  const key = new THREE.DirectionalLight(0xfffcf4, 2.1);
  key.position.set(-3, 7, 6);
  scene.add(key);
  const rim = new THREE.DirectionalLight(0xdaefff, 1.25);
  rim.position.set(3, 4, -3);
  scene.add(rim);
  const mascot = new THREE.Group();
  mascot.add(model);
  scene.add(mascot);
  const eyeOrigin = new THREE.Vector3(0, 1.58, 0.56);
  const faceForward = new THREE.Vector3(0, 0, 1);
  const localCamera = new THREE.Vector3();
  const targetLook = new THREE.Quaternion();
  const restingHead = new THREE.Quaternion();
  const inverseBody = new THREE.Quaternion();
  let disposed = false,
    lastPose = {};
  function resize() {
    if (disposed) return;
    const width = canvas.clientWidth || 220,
      height = canvas.clientHeight || 264;
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    render(lastPose);
  }
  function render({
    phase = 0,
    walking = 0,
    look = 1,
    reduced = false,
    wave = 0,
  } = {}) {
    if (disposed) return;
    lastPose = { phase, walking, look, reduced, wave };
    const hello = reduced
      ? 0
      : smooth(0, 0.2, wave) * (1 - smooth(0.78, 1, wave));
    const motion = reduced || walking < 0.005 ? 0 : walking;
    const gait = Math.sin(phase) * motion;
    // +Z projects straight toward the bottom of the page with this camera.
    mascot.rotation.set(0, 0, gait * 0.018);
    // Lower the hips as the legs extend so the supporting foot stays grounded.
    mascot.position.y = -0.035 * gait * gait;
    for (const { arm, leg, side } of rig.limbs) {
      if (arm) {
        // Let the hands trail the opposite foot and arc out at each reversal.
        const swing = side * Math.sin(phase - 0.18) * motion;
        const clearance = 0.22 * motion + 0.1 * swing * swing;
        arm.rotation.set(0.53 * swing, 0, side * (clearance - 0.82));
        arm.position.set(side * (0.36 + 0.04 * motion), 0.87, -0.045 * swing);
        if (hello) {
          arm.rotation.z = THREE.MathUtils.lerp(
            arm.rotation.z,
            side * (1.02 + 0.29 * Math.sin(wave * Math.PI * 8)),
            hello,
          );
          arm.position.x += side * 0.19 * hello;
          arm.position.z += 0.22 * hello;
        }
      }
      if (leg) {
        const stride = gait * side;
        // Neutral legs stay vertical and level; only travel adds a stride.
        leg.position.x = side * 0.19;
        leg.rotation.set(-stride * 0.34, 0, 0);
        leg.position.y =
          0.52 + Math.max(0, side * Math.cos(phase)) * motion * 0.055;
        leg.position.z = stride * 0.035;
      }
    }
    // At a stop the head's face normal targets the actual camera position,
    // including its elevated diagonal angle, instead of a fixed guessed tilt.
    inverseBody.copy(mascot.quaternion).invert();
    localCamera
      .copy(camera.position)
      .sub(mascot.position)
      .applyQuaternion(inverseBody);
    localCamera.sub(eyeOrigin).normalize();
    targetLook.setFromUnitVectors(faceForward, localCamera);
    rig.neck.quaternion
      .copy(restingHead)
      .slerp(targetLook, THREE.MathUtils.clamp(Math.max(look, hello), 0, 1));
    rig.facePivot.quaternion.copy(rig.neck.quaternion);
    rig.sprout.rotation.set(
      Math.cos(phase * 0.72) * motion * 0.055,
      0,
      Math.sin(phase - 0.75) * motion * 0.1,
    );
    for (const { blade, side, rest, points } of rig.leaves) {
      const beat = phase * 2 - side * 0.42;
      blade.rotation.z =
        side * ((side < 0 ? 0.64 : 0.34) + 0.105 * motion * Math.sin(beat));
      blade.rotation.x = motion * 0.22 * Math.cos(beat - 0.5);
      // Delay and amplify the bend along each blade, keeping its base fixed.
      for (let i = 0; i < points.count; i++) {
        const t = rest[3 * i];
        points.setY(
          i,
          rest[3 * i + 1] + 0.16 * motion * t * t * Math.sin(beat - 1.6 * t),
        );
      }
      points.needsUpdate = true;
      blade.geometry.computeVertexNormals();
    }
    canvas.dataset.eyeContact = look > 0.96 ? "camera" : "forward";
    canvas.dataset.armPose = hello ? "waving" : motion ? "swinging" : "lowered";
    canvas.dataset.stance = motion === 0 ? "attention" : "walking";
    canvas.dataset.walkDirection = "down";
    renderer.render(scene, camera);
  }
  const observer = new ResizeObserver(resize);
  observer.observe(canvas);
  resize();
  return {
    render,
    dispose() {
      if (disposed) return;
      disposed = true;
      observer.disconnect();
      const geometries = new Set(),
        materials = new Set(),
        skeletons = new Set();
      scene.traverse((node) => {
        if (node.geometry) geometries.add(node.geometry);
        if (node.material)
          for (const material of Array.isArray(node.material)
            ? node.material
            : [node.material])
            materials.add(material);
        if (node.skeleton) skeletons.add(node.skeleton);
      });
      for (const geometry of geometries) geometry.dispose();
      for (const material of materials) material.dispose();
      for (const skeleton of skeletons) skeleton.dispose();
      environment.dispose();
      renderer.dispose();
      renderer.forceContextLoss();
    },
  };
}
