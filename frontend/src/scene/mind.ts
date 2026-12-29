import {
  BufferGeometry,
  DoubleSide,
  Float32BufferAttribute,
  Group,
  InstancedBufferAttribute,
  InstancedMesh,
  LineBasicMaterial,
  LineSegments,
  Matrix4,
  Mesh,
  MeshBasicMaterial,
  NoToneMapping,
  PlaneGeometry,
  Points,
  Quaternion,
  RingGeometry,
  ShaderMaterial,
  Sprite,
  SpriteMaterial,
  Vector2,
  Vector3,
  Vector4,
} from "three";
import { drawWithBits, MOST_BITS, toLetters } from "../lib/bits";
import { brain, type Spot, seeded } from "./brain";
import { clamp, ease, SCAN_SECONDS } from "./math";
import { DIGIT, digits, halo, INK_RED, RED, randomBit } from "./parts";
import { Stage, type View } from "./stage";

const HITS = 8;
const RING = 1.16;
/** The brain looks to the right, and turns a little around that. */
const TURN = 0.95;

/** A brain made of 0s and 1s. Search lights up the places of the passages that fit. */
export class Mind extends Stage {
  private readonly head = new Group();
  private readonly ring = new Group();
  private readonly glow: Sprite;
  private readonly words: InstancedMesh;
  private readonly uniforms = {
    uDigits: { value: digits() },
    uTime: { value: 0 },
    uSize: { value: 1 },
    uFormed: { value: 0 },
    uPush: { value: 0 },
    uPointer: { value: new Vector2(9, 9) },
    uShape: { value: 1 },
    uRed: { value: this.isLight ? INK_RED : RED },
    uInk: { value: this.isLight ? 1 : 0 },
    uHits: { value: Array.from({ length: HITS }, () => new Vector4()) },
  };
  private readonly spots: Spot[];
  private places: Vector3[] = [];
  private written = "";

  constructor(...stage: ConstructorParameters<typeof Stage>) {
    super(...stage);
    this.renderer.toneMapping = NoToneMapping;
    this.spots = brain(innerWidth < 820 ? 12000 : 22000, seeded(7));
    this.scene.add(this.head, this.ring);
    this.ring.position.y = -0.86;
    this.head.add(this.buildBrain());
    this.glow = new Sprite(
      new SpriteMaterial({
        map: halo(),
        color: this.isLight ? "#ff8a94" : "#7a0f1c",
        opacity: this.isLight ? 0.3 : 0.55,
        blending: this.glowing,
        depthWrite: false,
      }),
    );
    this.glow.scale.set(5.6, 4.8, 1);
    this.glow.position.z = -1.2;
    this.scene.add(this.glow, this.buildAir());
    this.words = this.buildRing();
    this.places = this.choosePlaces(1);
    this.note("right", (at) => {
      const [best] = this.places;
      if (this.story.run === 0 || this.phase === "scan" || !best) return;
      this.head.localToWorld(at.copy(best));
      return `Best of ${HITS} passages`;
    });
  }

  protected view(width: number): View {
    const place = { yaw: 0, pitch: 0.21, target: [0, -0.17, 0] as View["target"] };
    if (this.frame === "panel" || width < 820) {
      return { ...place, at: [0.5, 0.5], fit: [0.96, 0.94], size: [2.7, 2.6] };
    }
    return { ...place, at: [0.68, 0.5], fit: [0.58, 0.94], size: [2.7, 2.6] };
  }

  protected change(before: { run: number }) {
    if (this.story.run !== before.run) this.places = this.choosePlaces(this.story.run);
  }

  /** Eight places on the side that faces the reader, not too close to each other. */
  private choosePlaces(run: number): Vector3[] {
    const random = seeded(311 * (run + 1));
    const chosen: Vector3[] = [];
    let apart = 0.42;
    while (chosen.length < HITS) {
      const spot = this.spots[Math.floor(random() * this.spots.length * 0.8)];
      if (!spot) continue;
      const [x, y, z] = new Vector3(...spot.out).normalize();
      const at = new Vector3(...spot.at);
      apart *= 0.9995; // so that this always ends
      const faces = (z ?? 0) * Math.cos(TURN) - (x ?? 0) * Math.sin(TURN);
      if (faces < 0.35 || (y ?? 0) < -0.2) continue;
      if (chosen.every((other) => other.distanceTo(at) > apart)) chosen.push(at);
    }
    return chosen;
  }

  private buildBrain() {
    const shape = new BufferGeometry();
    const starts: number[] = [];
    const bits: number[] = [];
    for (const { light } of this.spots) {
      // The bits come from the lines of a page.
      const line = Math.floor(Math.random() * 26);
      const isShort = line % 5 === 4;
      starts.push((Math.random() - 0.5) * (isShort ? 1.1 : 1.9), 1.15 - line * 0.09, 0);
      bits.push(randomBit(), light, Math.random());
    }
    const add = (name: string, values: number[]) =>
      shape.setAttribute(name, new Float32BufferAttribute(values, 3));
    add(
      "position",
      this.spots.flatMap((spot) => spot.at),
    );
    add(
      "normal",
      this.spots.flatMap((spot) => spot.out),
    );
    add("start", starts);
    add("bit", bits);
    const look = new ShaderMaterial({
      transparent: true,
      depthWrite: false,
      blending: this.glowing,
      uniforms: this.uniforms,
      vertexShader: `
        attribute vec3 start, bit; // bit: 0 or 1, light, and a random number
        uniform float uTime, uSize, uFormed, uPush, uShape, uInk;
        uniform vec2 uPointer;
        uniform vec4 uHits[${HITS}];
        uniform vec3 uRed;
        varying float vBit, vAlpha;
        varying vec3 vColor;
        void main() {
          float formed = smoothstep(0.0, 1.0, uFormed * 1.7 - bit.z * 0.7);
          vec3 at = mix(start, position, formed);
          at += vec3(sin(bit.z * 50.0), cos(bit.z * 70.0), sin(bit.z * 90.0)) * sin(formed * 3.1416) * 0.35;
          at *= 1.0 + 0.008 * sin(uTime * 1.1);
          vec4 seen = modelViewMatrix * vec4(at, 1.0);
          float facing = dot(normalize(normalMatrix * normal), normalize(-seen.xyz));
          float front = mix(0.7, smoothstep(-0.25, 0.35, facing), formed);
          float rim = pow(1.0 - abs(facing), 2.2) * formed;

          float hot = 0.0;
          for (int i = 0; i < ${HITS}; i++) {
            float away = distance(position, uHits[i].xyz);
            hot += uHits[i].w * exp(-away * away * 90.0);
          }
          hot = min(hot, 1.6) * formed;
          float wave = exp(-pow((fract(uTime * 0.12) * 3.2 - 1.5 - position.z) * 5.0, 2.0)) * 0.35 * formed;

          // The pointer pushes bits away.
          vec4 place = projectionMatrix * seen;
          vec2 wide = vec2(uShape, 1.0);
          vec2 apart = (place.xy / place.w - uPointer) * wide;
          float near = exp(-dot(apart, apart) * 26.0) * uPush;
          place.xy += normalize(apart + 1e-4) / wide * near * 0.09 * place.w;

          vec3 bone = mix(vec3(0.34, 0.07, 0.10), vec3(0.98, 0.78, 0.75), bit.y);
          vColor = bone * (0.8 + 0.3 * rim + wave * 1.5);
          vColor = mix(vColor, uRed * 1.7, clamp(hot, 0.0, 1.0));
          vColor += vec3(1.0, 0.7, 0.7) * max(hot - 0.8, 0.0) + vec3(0.8, 0.3, 0.32) * near;
          if (uInk > 0.5) {
            vColor = mix(vec3(0.80, 0.55, 0.57), vec3(0.13, 0.06, 0.08), bit.y);
            vColor = mix(vColor, uRed, clamp(hot * 1.3 + near + wave, 0.0, 1.0));
          }
          vAlpha = front * (0.16 + 0.84 * bit.y) * (0.8 + 0.2 * sin(uTime * (1.0 + bit.z * 2.0) + bit.z * 60.0));
          vAlpha = clamp(vAlpha + hot * 0.6 * front, 0.0, 1.0);
          vBit = bit.x;
          gl_PointSize = uSize * (1.0 + hot * 0.6 + near * 0.7) / -seen.z;
          gl_Position = place;
        }`,
      fragmentShader: `${DIGIT}
        varying float vBit, vAlpha;
        varying vec3 vColor;
        void main() {
          gl_FragColor = vec4(vColor, digit(vec2(gl_PointCoord.x, 1.0 - gl_PointCoord.y), vBit) * vAlpha);
        }`,
    });
    const points = new Points(shape, look);
    points.frustumCulled = false;
    return points;
  }

  private buildAir() {
    const places: number[] = [];
    const bits: number[] = [];
    for (let i = 0; i < 360; i++) {
      places.push((Math.random() - 0.5) * 9, Math.random() * 5, (Math.random() - 0.5) * 5 - 1);
      bits.push(randomBit(), Math.random());
    }
    const shape = new BufferGeometry();
    shape.setAttribute("position", new Float32BufferAttribute(places, 3));
    shape.setAttribute("bit", new Float32BufferAttribute(bits, 2));
    const look = new ShaderMaterial({
      transparent: true,
      depthWrite: false,
      blending: this.glowing,
      uniforms: this.uniforms,
      vertexShader: `
        attribute vec2 bit;
        uniform float uTime, uSize;
        varying float vBit, vAlpha;
        void main() {
          vec3 at = position;
          at.y = mod(at.y + uTime * (0.03 + bit.y * 0.05), 5.0) - 2.5;
          vec4 seen = modelViewMatrix * vec4(at, 1.0);
          vBit = bit.x;
          vAlpha = 0.07 + 0.25 * bit.y * bit.y;
          gl_PointSize = uSize * (1.2 + bit.y * 1.6) / -seen.z;
          gl_Position = projectionMatrix * seen;
        }`,
      fragmentShader: `${DIGIT}
        uniform float uInk;
        varying float vBit, vAlpha;
        void main() {
          float shape = digit(vec2(gl_PointCoord.x, 1.0 - gl_PointCoord.y), vBit);
          vec3 color = mix(vec3(1.0, 0.45, 0.45), vec3(0.72, 0.3, 0.35), uInk);
          gl_FragColor = vec4(color, shape * vAlpha);
        }`,
    });
    const air = new Points(shape, look);
    air.frustumCulled = false;
    return air;
  }

  /** A dial around the brain. Its letters are made of their own ASCII code. */
  private buildRing() {
    const look = new ShaderMaterial({
      transparent: true,
      depthWrite: false,
      side: DoubleSide,
      blending: this.glowing,
      uniforms: this.uniforms,
      vertexShader: `
        attribute float bit;
        varying vec2 vUv;
        varying float vBit, vFront;
        void main() {
          vUv = uv;
          vBit = bit;
          mat4 place = modelViewMatrix * instanceMatrix;
          // Only the side that faces the reader. The other one would be mirror writing.
          vFront = smoothstep(0.0, 0.75, normalize((place * vec4(0.0, 0.0, 1.0, 0.0)).xyz).z);
          gl_Position = projectionMatrix * place * vec4(position, 1.0);
        }`,
      fragmentShader: `${DIGIT}
        uniform float uInk;
        varying vec2 vUv;
        varying float vBit, vFront;
        void main() {
          vec3 color = mix(vec3(0.7, 0.12, 0.16), vec3(1.0, 0.86, 0.84), vFront);
          if (uInk > 0.5) color = vec3(0.13, 0.06, 0.08);
          gl_FragColor = vec4(color, digit(vUv, vBit) * vFront);
        }`,
    });
    const words = new InstancedMesh(new PlaneGeometry(1, 1), look, 2 * MOST_BITS);
    words.frustumCulled = false;
    this.ring.add(words);

    for (const [radius, opacity] of [
      [RING + 0.01, 0.5],
      [RING + 0.18, 0.16],
    ] as const) {
      const line = new MeshBasicMaterial({
        color: this.isLight ? "#dc1a2f" : "#ff4a57",
        transparent: true,
        opacity,
        side: DoubleSide,
      });
      const circle = new Mesh(new RingGeometry(radius, radius + 0.004, 160), line);
      circle.rotation.x = -Math.PI / 2;
      circle.position.y = -0.17;
      this.ring.add(circle);
    }
    const ends: number[] = [];
    for (let i = 0; i < 180; i++) {
      const angle = (i / 180) * 2 * Math.PI;
      for (const radius of [RING + 0.04, RING + (i % 15 === 0 ? 0.12 : 0.07)]) {
        ends.push(Math.cos(angle) * radius, -0.17, Math.sin(angle) * radius);
      }
    }
    const marks = new BufferGeometry();
    marks.setAttribute("position", new Float32BufferAttribute(ends, 3));
    const line = new LineBasicMaterial({
      color: this.isLight ? "#a8323f" : "#ff8088",
      transparent: true,
      opacity: 0.5,
    });
    this.ring.add(new LineSegments(marks, line));
    return words;
  }

  private writeWords() {
    const text = toLetters(this.story.words ?? "");
    if (text === this.written) return;
    this.written = text;
    const { bits, columns } = drawWithBits([text]);
    // Not wider than what faces the reader. The other half says the same.
    const step = Math.min(Math.PI / 130, 1.75 / Math.max(columns, 1));
    const cell = RING * step;
    const size = new Vector3(cell * 1.5, cell * 1.75, 1);
    const up = new Vector3(0, 1, 0);
    const place = new Matrix4();
    const turn = new Quaternion();
    const values: number[] = [];
    for (const half of [0, Math.PI]) {
      for (const { column, row, value } of bits) {
        const angle = (column - columns / 2) * step + half;
        const at = new Vector3(Math.sin(angle), 0, Math.cos(angle)).multiplyScalar(RING);
        at.y = (3 - row) * cell * 1.15;
        place.compose(at, turn.setFromAxisAngle(up, angle), size);
        this.words.setMatrixAt(values.length, place);
        values.push(Number(value));
      }
    }
    this.words.count = values.length;
    this.words.instanceMatrix.needsUpdate = true;
    const attribute = new InstancedBufferAttribute(new Float32Array(values), 1);
    this.words.geometry.setAttribute("bit", attribute);
  }

  protected update(seconds: number) {
    const { uniforms, time } = this;
    this.writeWords();
    uniforms.uTime.value = time;
    uniforms.uShape.value = this.width / this.height;
    uniforms.uSize.value =
      this.renderer.domElement.height * 0.047 * clamp(this.distance / 5.5, 0.6, 1.6);
    uniforms.uFormed.value = ease(uniforms.uFormed.value, 1.02, 1, seconds);
    uniforms.uPush.value = ease(uniforms.uPush.value, this.isInside ? 1 : 0, 6, seconds);
    if (this.isInside) uniforms.uPointer.value.lerp(this.pointer, 1 - Math.exp(-12 * seconds));

    this.head.rotation.set(0, TURN + Math.sin(time * 0.22) * 0.22 + this.look.x * 0.35, 0.04);
    this.ring.rotation.y = Math.sin(time * 0.16) * 0.22;
    this.glow.quaternion.copy(this.camera.quaternion);

    this.places.forEach((place, index) => {
      const hit = uniforms.uHits.value[index];
      if (!hit) return;
      hit.set(place.x, place.y, place.z, ease(hit.w, this.strength(index), 7, seconds));
    });
  }

  /** How brightly a place is lit. */
  private strength(index: number): number {
    if (this.story.run === 0) return 0.35 + 0.35 * Math.sin(this.time * 0.8 + index * 2.4);
    if (this.phase === "scan") return clamp((this.age / SCAN_SECONDS) * 9 - index);
    return index === 0 ? 1.5 : 0.6;
  }
}
