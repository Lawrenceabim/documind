import {
  BufferGeometry,
  CatmullRomCurve3,
  CircleGeometry,
  Color,
  CylinderGeometry,
  DirectionalLight,
  DoubleSide,
  Euler,
  Float32BufferAttribute,
  Group,
  InstancedBufferAttribute,
  InstancedMesh,
  type Material,
  Matrix4,
  Mesh,
  MeshBasicMaterial,
  MeshStandardMaterial,
  MultiplyBlending,
  type Object3D,
  PCFShadowMap,
  PlaneGeometry,
  PointLight,
  Points,
  Quaternion,
  ShaderMaterial,
  Sprite,
  SpriteMaterial,
  TubeGeometry,
  Vector3,
} from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import { Reflector } from "three/addons/objects/Reflector.js";
import { drawWithBits, MOST_BITS, toLetters } from "../lib/bits";
import { clamp, ease, mix, SCAN_SECONDS, smooth } from "./math";
import { type Box, drawQuote, drawSheet, HEIGHT, type Sheet, WIDTH } from "./paper";
import { DIGIT, digits, halo, INK_RED, pictureOf, RED, randomBit, ruler, studio } from "./parts";
import { release, Stage, type Story, type View } from "./stage";

const TALL = HEIGHT / WIDTH; // a page is 1 wide
const FLOOR = -0.86;
const MOST_PAGES = 5;
const GAP = 0.5;
/** So long the laser stays on the quote of a new answer. */
const REST_SECONDS = 2.5;

type Page = {
  sheet: Sheet;
  canvas: HTMLCanvasElement;
  mesh: Mesh<BufferGeometry, MeshStandardMaterial>;
  /** 0 in its row, 1 pulled out to the side. */
  out: number;
  lift: number;
};

/** Pages hang in a row, a sheet of laser light reads them, and the proof lifts out. */
export class Laser extends Stage {
  private readonly world = new Group();
  private readonly laser = {
    uHeight: { value: 0.7 },
    uPower: { value: 1 },
    /** Which way the light moves: 1 is down, -1 is up, 0 is at rest. */
    uWay: { value: 0 },
    uTime: { value: 0 },
    uRed: { value: this.isLight ? INK_RED : RED },
    uInk: { value: this.isLight ? 1 : 0 },
    uDigits: { value: digits() },
  };
  private pages: Page[] = [];
  private readonly card = this.makeCard();
  private readonly marks = new Group();
  private readonly head = new Group();
  private readonly fan: Mesh;
  private readonly dust: Points<BufferGeometry, ShaderMaterial>;
  private readonly words: InstancedMesh;
  /** Too bright or too fine for a reflection. */
  private readonly unreflected: Object3D[] = [];
  private boxes: Box[] = [];
  private written = "";
  private hovered = -1;
  private dim = 0;
  private y = 0.7;
  /** Where the laser is on its way down and up, as an angle. It starts at the top. */
  private sweep = Math.PI / 2;
  protected override mostTurn = 0.3; // further, and the pages would be too thin to read

  constructor(...stage: ConstructorParameters<typeof Stage>) {
    super(...stage);
    this.scene.add(this.world);
    this.scene.environment = studio(
      this.renderer,
      [
        ["#ffffff", 9, 2.2, 5, -5, 3, 3],
        ["#dfe6ff", 3, 1, 5, 5, 2, -4],
        ["#ffffff", 2, 6, 1, 0, 6, 0],
      ],
      this.isLight ? "#d8d2d1" : undefined,
    );
    this.scene.environmentIntensity = this.isLight ? 0.5 : 0.75;
    const front = new DirectionalLight(
      this.isLight ? "#ffffff" : "#fff6f0",
      this.isLight ? 3.7 : 4.2,
    );
    front.position.set(-3.2, 2.6, 3.4);
    if (this.isLight) {
      front.position.set(2.8, 2.8, 4); // so that no page shades the one with the quote
      this.castShadows(front);
    }
    const back = new DirectionalLight("#c9d4ff", this.isLight ? 0.5 : 1.6);
    back.position.set(3, 1.5, -4);
    this.scene.add(front, back, this.card);
    this.world.add(this.marks);

    this.buildMachine();
    this.fan = this.buildFan();
    this.dust = this.buildDust();
    this.words = this.buildWords();
    this.buildFloor();
    this.addNotes();
  }

  /** On a light page only shadows keep white paper apart from white paper. */
  private castShadows(lamp: DirectionalLight) {
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = PCFShadowMap;
    lamp.castShadow = true;
    lamp.shadow.mapSize.set(1024, 1024);
    lamp.shadow.radius = 5;
    lamp.shadow.normalBias = 0.03;
    Object.assign(lamp.shadow.camera, { left: -2.2, right: 2.2, top: 1.8, bottom: -1.8 });
    this.card.castShadow = true;
  }

  protected view(width: number, height: number): View {
    const place = { yaw: 0.5, pitch: 0.34, target: [0.22, -0.12, 0.25] as View["target"] };
    if (this.frame === "panel")
      return { ...place, at: [0.52, 0.5], fit: [0.98, 0.96], size: [3.1, 2.8] };
    this.menu = 0;
    if (width < 820) return { ...place, at: [0.55, 0.5], fit: [1, 0.96], size: [3, 2.6] };
    this.menu = 80;
    const part = this.menu / height;
    // On a light page the dark machine must not touch the headline.
    const at: View["at"] = [this.isLight ? 0.71 : 0.69, 0.5 + part / 2];
    const fit: View["fit"] = [this.isLight ? 0.56 : 0.6, 0.97 - part];
    return { ...place, at, fit, size: [3.3, 2.95] };
  }

  protected change(before: Story) {
    const { sheets, proof } = this.story;
    if (sheets !== before.sheets) this.setPages(sheets.slice(0, MOST_PAGES));
    if (proof === before.proof && sheets === before.sheets) return;
    release(...this.marks.children);
    this.marks.clear();
    this.boxes = [];
    const page = proof && this.pages[proof.sheet];
    if (!page) return;
    // Drawn again, because a quote far down has to move into view.
    this.boxes = drawSheet(page.canvas, page.sheet, proof.quote);
    if (page.mesh.material.map) page.mesh.material.map.needsUpdate = true;
    for (const box of this.boxes) this.marks.add(markOf(box));
    const canvas = document.createElement("canvas");
    drawQuote(canvas, proof.quote);
    const [, , , , face] = this.card.material as MeshStandardMaterial[];
    if (!face) return;
    face.map?.dispose();
    face.map = face.emissiveMap = pictureOf(canvas, this.renderer);
    this.card.geometry.dispose();
    this.card.geometry = new RoundedBoxGeometry(1, canvas.height / canvas.width, 0.02, 3, 0.008);
  }

  private setPages(sheets: Sheet[]) {
    const before = this.pages;
    this.pages = sheets.map((sheet, index) => {
      const same = before[index];
      if (same?.sheet.key === sheet.key) return same;
      const canvas = document.createElement("canvas");
      drawSheet(canvas, sheet);
      const material = new MeshStandardMaterial({
        map: pictureOf(canvas, this.renderer),
        roughness: 0.78,
        side: DoubleSide,
      });
      this.cutWithLaser(material);
      const mesh = new Mesh(bentPaper(index), material);
      mesh.castShadow = mesh.receiveShadow = this.isLight;
      this.world.add(mesh);
      return { sheet, canvas, mesh, out: 0, lift: 0 };
    });
    for (const page of before) {
      if (this.pages.includes(page)) continue;
      page.mesh.removeFromParent();
      release(page.mesh);
    }
  }

  /** Adds the red line to a material: bright where the sheet of light cuts it. */
  private cutWithLaser(material: MeshStandardMaterial) {
    material.onBeforeCompile = (shader) => {
      Object.assign(shader.uniforms, this.laser);
      shader.vertexShader = shader.vertexShader
        .replace("#include <common>", "#include <common>\nvarying float vHeight;")
        .replace(
          "#include <project_vertex>",
          "#include <project_vertex>\nvHeight = (modelMatrix * vec4(transformed, 1.0)).y;",
        );
      shader.fragmentShader = shader.fragmentShader
        .replace(
          "#include <common>",
          `#include <common>
          varying float vHeight;
          uniform float uHeight, uPower, uWay, uInk;
          uniform vec3 uRed;`,
        )
        .replace(
          "#include <opaque_fragment>",
          `float away = abs(vHeight - uHeight);
          float pixel = fwidth(vHeight);
          float line = (1.0 - smoothstep(pixel * 0.6, pixel * 1.8 + 0.0022, away)) * uPower;
          float near = (exp(-away * 22.0) * 0.6 + exp(-away * 5.0) * 0.26) * uPower;
          // Paper that was just read glows for a moment, so the eye sees which way the light goes.
          float behind = (vHeight - uHeight) * sign(uWay);
          float trail = smoothstep(0.0, 0.03, behind) * exp(-behind * 4.5) * abs(uWay) * uPower;
          float paper = smoothstep(0.0, 0.3, diffuseColor.r); // 0 where there is ink
          if (uInk > 0.5) {
            outgoingLight *= mix(vec3(1.0), vec3(1.0, 0.36, 0.4), clamp(near * 1.1 + trail * 0.5, 0.0, 1.0));
            outgoingLight = mix(outgoingLight, vec3(0.95, 0.02, 0.05), line);
          } else {
          outgoingLight *= 1.0 - 0.7 * near;
          outgoingLight += uRed * near * (0.3 + paper * 1.5);
          outgoingLight += uRed * trail * (0.1 + paper * 0.5);
          outgoingLight += vec3(1.0, 0.8, 0.78) * paper * exp(-away * 9.0) * 0.34 * uPower;
          outgoingLight += (uRed * 2.2 + vec3(0.9, 0.45, 0.45)) * line;
          }
          #include <opaque_fragment>`,
        );
    };
  }

  private makeCard() {
    const edge = new MeshStandardMaterial({
      color: this.isLight ? "#dc1a2f" : "#d9d4d0",
      roughness: 0.6,
    });
    const face = new MeshStandardMaterial({
      roughness: 0.6,
      emissive: "#ffffff",
      emissiveIntensity: this.isLight ? 0.4 : 0.16,
    });
    const card = new Mesh<BufferGeometry, Material[]>(new BufferGeometry(), [
      edge,
      edge,
      edge,
      edge,
      face,
      edge,
    ]);
    card.visible = false;
    return card;
  }

  /** The head that sends the light. It slides on a rail with a scale in millimetres. */
  private buildMachine() {
    const metal = new MeshStandardMaterial({ color: "#3b3b40", metalness: 1, roughness: 0.32 });
    const dark = new MeshStandardMaterial({ color: "#131315", metalness: 0.85, roughness: 0.42 });
    const steel = new MeshStandardMaterial({ color: "#c9c9ce", metalness: 1, roughness: 0.2 });
    const add = (
      parent: Group,
      shape: BufferGeometry,
      look: Material,
      x: number,
      y: number,
      z: number,
    ) => {
      const mesh = new Mesh(shape, look);
      mesh.position.set(x, y, z);
      parent.add(mesh);
      return mesh;
    };
    const box = (width: number, height: number, depth: number, radius: number) =>
      new RoundedBoxGeometry(width, height, depth, 3, radius);

    const rail = new Group();
    rail.position.set(-0.98, 0, 0.95);
    this.world.add(rail);
    add(rail, box(0.1, 1.86, 0.1, 0.012), dark, 0, 0.07, 0);
    for (const z of [-0.066, 0.066]) {
      add(rail, new CylinderGeometry(0.011, 0.011, 1.8, 16), steel, 0.03, 0.07, z);
    }
    add(rail, box(0.42, 0.05, 0.42, 0.02), metal, 0, FLOOR + 0.028, 0);
    add(rail, box(0.2, 0.07, 0.2, 0.02), dark, 0, 1.02, 0);
    const scale = new MeshStandardMaterial({
      map: pictureOf(ruler(), this.renderer),
      roughness: 0.5,
    });
    add(rail, new PlaneGeometry(0.08, TALL * 1.024), scale, 0, 0, 0.0512);

    const { head } = this;
    head.scale.setScalar(1.35);
    rail.add(head);
    add(head, box(0.2, 0.2, 0.26, 0.03), metal, 0.03, 0, 0);
    add(head, box(0.12, 0.13, 0.2, 0.02), dark, 0.16, 0, 0);
    for (let fin = 0; fin < 6; fin++) {
      add(head, box(0.012, 0.17, 0.24, 0.004), dark, -0.09 - fin * 0.022, 0, 0);
    }
    for (const x of [-0.042, 0.102]) {
      for (const y of [-0.07, 0.07]) {
        const bolt = add(head, new CylinderGeometry(0.012, 0.012, 0.012, 6), steel, x, y, 0.133);
        bolt.rotation.x = Math.PI / 2;
      }
    }
    const lens = add(head, new CylinderGeometry(0.045, 0.052, 0.05, 40), steel, 0.24, 0, 0);
    lens.rotation.z = -Math.PI / 2;
    const shine = new MeshBasicMaterial({ color: new Color(4, 0.9, 0.9) });
    const eye = add(head, new CircleGeometry(0.032, 32), shine, 0.267, 0, 0);
    eye.rotation.y = Math.PI / 2;
    const cable = new CatmullRomCurve3([
      new Vector3(-0.2, 0, -0.05),
      new Vector3(-0.42, -0.12, -0.1),
      new Vector3(-0.4, -0.45, -0.12),
      new Vector3(-0.2, -0.7, -0.1),
    ]);
    // On a light page it would run through the headline.
    if (!this.isLight) add(head, new TubeGeometry(cable, 40, 0.013, 10), dark, 0, 0, 0);

    const light = new PointLight("#ff2a3a", 3.4, 4, 1.6);
    light.position.set(0.42, 0, 0.12);
    const flare = new Sprite(
      new SpriteMaterial({
        map: halo(),
        color: "#ff3b48",
        opacity: 0.8,
        blending: this.glowing,
        depthWrite: false,
      }),
    );
    flare.scale.setScalar(0.62);
    flare.position.set(0.28, 0, 0);
    head.add(light, flare);
    this.unreflected.push(eye, flare);
  }

  /** The light itself: a flat triangle from the lens, with some smoke that makes it visible. */
  private buildFan() {
    const shape = new BufferGeometry();
    const corners = [-0.6, 0, 0.95, 2.5, 0, -2.3, 2.5, 0, 1.9];
    shape.setAttribute("position", new Float32BufferAttribute(corners, 3));
    shape.setAttribute("uv", new Float32BufferAttribute([0, 0.5, 1, 0, 1, 1], 2));
    const look = new ShaderMaterial({
      transparent: true,
      depthWrite: false,
      side: DoubleSide,
      blending: this.glowing,
      uniforms: this.laser,
      vertexShader: `
        varying vec2 vUv;
        varying vec3 vAt;
        void main() {
          vUv = uv;
          vAt = position;
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }`,
      fragmentShader: `
        varying vec2 vUv;
        varying vec3 vAt;
        uniform float uTime, uPower, uInk;
        uniform vec3 uRed;
        float hash(vec2 p) { return fract(sin(dot(p, vec2(12.9, 78.2))) * 43758.5); }
        float noise(vec2 p) {
          vec2 i = floor(p), f = fract(p);
          f = f * f * (3.0 - 2.0 * f);
          return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x),
                     mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
        }
        void main() {
          float angle = (vUv.y - 0.5) / max(vUv.x, 0.02);
          float side = 1.0 - smoothstep(0.3, 0.5, abs(angle));
          float smoke = noise(vAt.xz * 3.0 + uTime * 0.12) * 0.6 + noise(vAt.xz * 9.0 - uTime * 0.2) * 0.4;
          float rays = 0.75 + 0.25 * sin(angle * 140.0);
          float away = vAt.x + 0.6;
          float light = side * rays * (0.14 + 0.55 * smoke) * exp(-away * 0.34);
          light *= 1.0 - smoothstep(2.3, 3.2, away);
          float pulse = fract(away * 0.7 - uTime * 0.8); // light that runs away from the lens
          light *= 0.8 + 0.7 * smoothstep(0.55, 0.95, pulse) * (1.0 - smoothstep(0.95, 1.0, pulse));
          gl_FragColor = vec4(uRed * 1.25 + vec3(0.14, 0.05, 0.05), min(light * 3.4, 0.95) * uPower);
          if (uInk > 0.5) gl_FragColor = vec4(uRed, min(light * 1.5, 0.42) * uPower);
        }`,
    });
    const fan = new Mesh(shape, look);
    this.world.add(fan);
    return fan;
  }

  /** Loose 0s and 1s in the air. They light up where the laser hits them. */
  private buildDust() {
    const places: number[] = [];
    const bits: number[] = [];
    for (let i = 0; i < 520; i++) {
      places.push((Math.random() - 0.42) * 4.6, Math.random() * 2.4, (Math.random() - 0.5) * 3.8);
      bits.push(Math.random(), randomBit());
    }
    const shape = new BufferGeometry();
    shape.setAttribute("position", new Float32BufferAttribute(places, 3));
    shape.setAttribute("bit", new Float32BufferAttribute(bits, 2));
    const look = new ShaderMaterial({
      transparent: true,
      depthWrite: false,
      blending: this.glowing,
      uniforms: { ...this.laser, uSize: { value: 1 } },
      vertexShader: `
        attribute vec2 bit;
        uniform float uTime, uHeight, uSize, uPower;
        varying float vBit, vLight;
        void main() {
          vec3 at = position;
          at.y = mod(at.y + uTime * (0.02 + bit.x * 0.05), 2.4) - 0.86;
          at.x += sin(uTime * 0.3 + bit.x * 40.0) * 0.09;
          vBit = bit.y;
          vLight = 0.11 + exp(-abs(at.y - uHeight) * 16.0) * uPower;
          vec4 seen = modelViewMatrix * vec4(at, 1.0);
          // Right in front of the camera a digit would be a large block.
          vLight *= smoothstep(1.0, 1.8, -seen.z);
          gl_PointSize = uSize * (0.6 + bit.x * 0.7) * (1.0 + vLight * 0.5) / -seen.z;
          gl_Position = projectionMatrix * seen;
        }`,
      fragmentShader: `${DIGIT}
        uniform vec3 uRed;
        uniform float uInk;
        varying float vBit, vLight;
        void main() {
          float shape = digit(vec2(gl_PointCoord.x, 1.0 - gl_PointCoord.y), vBit);
          float light = clamp(vLight, 0.0, 1.0);
          gl_FragColor = vec4(mix(vec3(0.75, 0.7, 0.72), uRed * 1.7 + 0.2, light), shape * min(light * 1.5, 1.0));
          if (uInk > 0.5) gl_FragColor.rgb = mix(vec3(0.55, 0.38, 0.41), uRed, light);
        }`,
    });
    const dust = new Points(shape, look);
    dust.frustumCulled = false;
    this.world.add(dust);
    return dust;
  }

  /** Words on the floor, written with the 0s and 1s of their own ASCII code. */
  private buildWords() {
    const look = new ShaderMaterial({
      transparent: true,
      depthWrite: false,
      blending: this.glowing,
      uniforms: this.laser,
      vertexShader: `
        attribute vec3 bit;
        varying vec2 vUv;
        varying vec3 vBit;
        void main() {
          vBit = bit;
          vUv = uv;
          gl_Position = projectionMatrix * modelViewMatrix * instanceMatrix * vec4(position, 1.0);
        }`,
      fragmentShader: `${DIGIT}
        uniform float uTime, uInk;
        uniform vec3 uRed;
        varying vec2 vUv;
        varying vec3 vBit; // 0 or 1, place in the line, and when it appears
        void main() {
          float shine = exp(-pow((fract(uTime * 0.13) * 1.5 - 0.2 - vBit.y) * 9.0, 2.0));
          float shown = smoothstep(vBit.z, vBit.z + 0.25, uTime * 0.45 + 0.05);
          gl_FragColor = vec4(uRed * 1.9 + vec3(0.5, 0.22, 0.22) + shine * 0.6,
                              digit(vUv, vBit.x) * shown * (0.8 + shine * 0.2));
          if (uInk > 0.5) gl_FragColor.rgb = mix(uRed, vec3(0.13, 0.06, 0.08), shine * 0.6);
        }`,
    });
    const words = new InstancedMesh(new PlaneGeometry(1, 1), look, MOST_BITS);
    words.frustumCulled = false;
    this.world.add(words);
    return words;
  }

  private writeWords() {
    const text = toLetters(this.story.words ?? "");
    if (text === this.written) return;
    this.written = text;
    const { bits, columns } = drawWithBits([text]);
    const cell = Math.min(1 / 62, 1.7 / Math.max(columns, 1)); // a long line gets smaller letters
    const flat = new Quaternion().setFromEuler(new Euler(-Math.PI / 2, 0, 0));
    const size = new Vector3(cell * 1.5, cell * 2, 1);
    const place = new Matrix4();
    const data: number[] = [];
    bits.forEach(({ column, row, value }, index) => {
      const x = (column - columns / 2) * cell + 0.42;
      place.compose(new Vector3(x, FLOOR + 0.006, 1.36 + row * cell * 1.5), flat, size);
      this.words.setMatrixAt(index, place);
      data.push(Number(value), column / columns, this.time === 0 ? Math.random() * 0.8 : -1);
    });
    this.words.count = bits.length;
    this.words.instanceMatrix.needsUpdate = true;
    this.words.geometry.setAttribute(
      "bit",
      new InstancedBufferAttribute(new Float32Array(data), 3),
    );
  }

  /** A dark floor that reflects the pages, a little blurred. */
  private buildFloor() {
    const floor = new Reflector(new PlaneGeometry(14, 14), {
      textureWidth: 768,
      textureHeight: 512,
      clipBias: 0.002,
      shader: {
        name: "Floor",
        uniforms: {
          color: { value: null },
          tDiffuse: { value: null },
          textureMatrix: { value: null },
        },
        vertexShader: `
          uniform mat4 textureMatrix;
          varying vec4 vMirror;
          varying vec3 vAt;
          void main() {
            vMirror = textureMatrix * vec4(position, 1.0);
            vAt = (modelMatrix * vec4(position, 1.0)).xyz;
            gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
          }`,
        fragmentShader: `
          uniform sampler2D tDiffuse;
          uniform float uPower, uHeight, uInk;
          varying vec4 vMirror;
          varying vec3 vAt;
          void main() {
            vec3 mirrored = vec3(0);
            float covered = 0.0;
            for (int i = -2; i <= 2; i++)
              for (int j = -1; j <= 1; j++)
              {
                vec4 seen = texture2D(tDiffuse, vMirror.xy / vMirror.w + vec2(j, i) * vec2(0.0035, 0.0056));
                mirrored += min(seen.rgb, vec3(1.0)); // no sparks
                covered += seen.a / 15.0;
              }
            float away = length(vAt.xz);
            float glow = exp(-away * 1.1) * (0.35 + 0.65 * exp(-(uHeight + 0.86) * 1.2)) * uPower;
            vec2 grid = abs(fract(vAt.xz * 2.0 + 0.5) - 0.5) / 2.0;
            bool isCross = (grid.x < 0.0018 && grid.y < 0.02) || (grid.y < 0.0018 && grid.x < 0.02);
            vec3 color = mirrored / 15.0 * 0.22 + vec3(0.42, 0.02, 0.04) * glow * 0.32;
            if (isCross) color += vec3(0.16, 0.13, 0.14);
            gl_FragColor = vec4(color, (1.0 - smoothstep(1.2, 4.6, away)) * 0.95);
            if (uInk > 0.5) { // see-through where nothing is mirrored, so that the page is the floor
              float seen = covered * 0.3;
              float red = glow * 0.16;
              float cross = isCross ? 0.35 : 0.0;
              float all = max(max(seen, red), cross);
              color = (mirrored / 15.0 * 0.55 * 0.3 + vec3(0.72, 0.02, 0.05) * red + vec3(0.3, 0.2, 0.22) * cross)
                / max(seen + red + cross, 0.001);
              gl_FragColor = vec4(color, all * (1.0 - smoothstep(1.2, 3.4, away)));
            }
            #include <colorspace_fragment>
          }`,
      },
    });
    const look = floor.material as ShaderMaterial;
    look.transparent = true;
    Object.assign(look.uniforms, {
      uPower: this.laser.uPower,
      uHeight: this.laser.uHeight,
      uInk: this.laser.uInk,
    });
    floor.rotation.x = -Math.PI / 2;
    floor.position.y = FLOOR;
    const mirror = floor.onBeforeRender;
    this.unreflected.push(this.fan, this.dust, this.words);
    floor.onBeforeRender = (...scene) => {
      for (const part of this.unreflected) part.visible = false;
      mirror.apply(floor, scene);
      for (const part of this.unreflected) part.visible = true;
    };
    this.scene.add(floor);
  }

  private addNotes() {
    this.note("right", (at) => {
      this.head.localToWorld(at.set(0.06, 0.1, 0.1));
      return `${Math.round(clamp(0.5 - this.y / TALL) * 297)} mm from the top`;
    });
    this.note("right", (at) => {
      const page = this.pages[this.hovered] ?? this.proven;
      if (!page) return;
      page.mesh.localToWorld(at.set(0.4, TALL / 2, 0.02));
      return page.sheet.place;
    });
    this.note("left down", (at) => {
      if (!this.proven || this.age < 1) return;
      this.card.localToWorld(at.set(0.3, -0.08, 0.02));
      return `Exact match, ${this.story.proof?.quote.length} characters`;
    });
  }

  /** The page with the proof, once the answer is there. */
  private get proven(): Page | undefined {
    const { proof } = this.story;
    return this.phase === "open" && proof && this.boxes.length > 0
      ? this.pages[proof.sheet]
      : undefined;
  }

  protected update(seconds: number) {
    const { uTime, uPower, uHeight, uWay } = this.laser;
    this.writeWords();
    uTime.value = this.time;
    (this.dust.material.uniforms.uSize as { value: number }).value =
      this.renderer.domElement.height * 0.075;

    const { proven } = this;
    const isScan = this.phase === "scan";
    if (isScan) this.sweep = Math.PI / 2;
    else if (this.isMoving) this.sweep += (seconds * Math.PI * 2) / this.sweepSeconds;
    const before = this.y;
    this.y = ease(this.y, this.laserGoal(proven), isScan ? 14 : 5, seconds);
    const way = this.isMoving ? clamp((before - this.y) / seconds / 0.4, -1, 1) : 0;
    uWay.value = ease(uWay.value, way, 8, seconds);
    const foundNothing = this.phase === "open" && !proven && this.story.run > 0;
    uPower.value = ease(uPower.value, foundNothing ? 0.55 : 1, 3, seconds);
    uHeight.value = this.head.position.y = this.fan.position.y = this.y;

    this.ray.setFromCamera(this.pointer, this.camera);
    const [hit] = this.isInside ? this.ray.intersectObjects(this.pages.map((p) => p.mesh)) : [];
    this.hovered = this.pages.findIndex((page) => page.mesh === hit?.object);

    this.dim = ease(this.dim, proven ? 1 : 0, 2, seconds);
    this.pages.forEach((page, index) => {
      const isProven = page === proven;
      page.out = ease(page.out, isProven ? 1 : 0, 3.4, seconds);
      page.lift = ease(page.lift, this.hovered === index && !isProven ? 1 : 0, 7, seconds);
      page.mesh.position.set(
        page.out * 0.74 + page.lift * 0.12,
        Math.sin(this.time * 0.7 + index) * 0.008,
        ((this.pages.length - 1) / 2 - index) * (GAP + this.look.x * 0.06),
      );
      page.mesh.rotation.y = page.out * -0.05;
      const plain = this.isLight ? mix(0.95, 0.72, this.dim) : mix(0.3, 0.13, this.dim);
      page.mesh.material.color.setScalar(mix(plain, 1, Math.max(page.out, page.lift * 0.5)));
    });
    this.moveProof(proven);
  }

  private laserGoal(proven: Page | undefined): number {
    if (this.phase === "scan") return Math.cos((this.age / SCAN_SECONDS) * Math.PI * 2) * 0.72;
    if (this.isSteered && this.phase === "open") {
      this.ray.setFromCamera(this.pointer, this.camera);
      const { origin, direction } = this.ray.ray;
      const height = origin.y + (direction.y * (0.2 - origin.z)) / direction.z;
      return clamp(height, -0.72, 0.8);
    }
    const [box] = this.boxes;
    // First it shows the quote, then it goes on reading.
    const quote = proven && box && (!this.isMoving || this.age < REST_SECONDS);
    return quote ? middleOf(box).y : 0.72 * Math.sin(this.sweep);
  }

  /** Down and up once. Faster while the model works than next to an answer that someone reads. */
  private get sweepSeconds() {
    return this.phase === "wait" ? 4.5 : 7;
  }

  /** The sentence leaves its page and comes towards the reader. */
  private moveProof(proven: Page | undefined) {
    const [box] = this.boxes;
    this.marks.visible = this.card.visible = proven !== undefined && box !== undefined;
    if (!proven || !box) return;
    const { mesh, out } = proven;
    this.marks.position.copy(mesh.position);
    this.marks.rotation.copy(mesh.rotation);
    for (const mark of this.marks.children) {
      const look = (mark as Mesh<BufferGeometry, MeshBasicMaterial>).material;
      look.color.setRGB(1, mix(1, 0.6, out), mix(1, 0.63, out));
    }

    const part = smooth(0.7, 1.7, this.age);
    mesh.updateWorldMatrix(true, false);
    const from = mesh.localToWorld(middleOf(box).setZ(0.07));
    // Below the laser, so that the light does not wash out the words.
    const below = clamp(from.y - 0.3, -0.45, 0.6) + 0.012 * Math.sin(this.time);
    const { card } = this;
    card.position.lerpVectors(from, new Vector3(1.12, below, 1.2), part);
    card.position.y += Math.sin(part * Math.PI) * 0.12;
    card.scale.setScalar(mix(box.width, 1.12, part));
    card.quaternion.copy(this.camera.quaternion).slerp(mesh.quaternion, mix(1, 0.25, part));
    card.visible = part > 0;
  }
}

const middleOf = (box: Box) =>
  new Vector3(box.x + box.width / 2 - 0.5, (0.5 - box.y - box.height / 2) * TALL, 0);

function markOf(box: Box) {
  const mark = new Mesh(
    new PlaneGeometry(box.width, box.height * TALL),
    new MeshBasicMaterial({
      transparent: true,
      depthWrite: false,
      blending: MultiplyBlending,
      premultipliedAlpha: true,
      toneMapped: false,
    }),
  );
  mark.position.copy(middleOf(box)).setZ(0.05);
  return mark;
}

/** No sheet of paper hangs completely flat. */
function bentPaper(index: number) {
  const shape = new PlaneGeometry(1, TALL, 24, 1);
  const at = shape.getAttribute("position");
  for (let i = 0; i < at.count; i++) {
    const x = at.getX(i);
    at.setZ(i, 0.035 * Math.cos(x * 3) + 0.012 * Math.sin(x * 5 + index));
  }
  shape.computeVertexNormals();
  return shape;
}
