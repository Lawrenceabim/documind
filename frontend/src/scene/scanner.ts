import {
  type BufferGeometry,
  type CanvasTexture,
  CircleGeometry,
  Color,
  CylinderGeometry,
  DirectionalLight,
  DoubleSide,
  Group,
  type Material,
  Mesh,
  MeshBasicMaterial,
  MeshPhysicalMaterial,
  MeshStandardMaterial,
  type Object3D,
  PCFShadowMap,
  PlaneGeometry,
  PointLight,
  ShaderMaterial,
  SpotLight,
  type Texture,
  TorusGeometry,
  Vector2,
  Vector4,
} from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import { drawWithBits } from "../lib/bits";
import { clamp, ease, mix, SCAN_SECONDS, smooth } from "./math";
import { type Box, drawSheet, HEIGHT, WIDTH } from "./paper";
import { MONO, pictureOf, ruler, studio } from "./parts";
import { Stage, type Story, type View } from "./stage";

const WIDE = 1.5;
const TALL = (WIDE * HEIGHT) / WIDTH;
const LENS = 0.27;
/** The lens hangs in front of the bridge that carries it. */
const LENS_REACH = 0.36;
const PAPER = 0.152;

type Place = [number, number, number];

/** Shader code: marks up to three lines of a quote, one after the other, like a pen. */
const PEN = `
  uniform vec4 uLine[3];
  uniform float uDrawn; // how many lines are marked
  vec3 marked(vec2 uv, vec3 color) {
    vec2 at = vec2(uv.x, 1.0 - uv.y);
    float ink = 0.0;
    for (int i = 0; i < 3; i++) {
      vec4 box = uLine[i];
      float width = box.z * clamp(uDrawn - float(i), 0.0, 1.0);
      ink = max(ink, step(box.x, at.x) * step(at.x, box.x + width) * step(box.y, at.y) * step(at.y, box.y + box.w));
    }
    return mix(color, color * vec3(1.0, 0.42, 0.44), ink);
  }
`;

/** A machine that the reader steers. Its lens enlarges the page, and a pen marks the quote. */
export class Scanner extends Stage {
  private readonly bridge = new Group();
  private readonly carriage = new Group();
  private readonly lens = new Group();
  private readonly pen = {
    uLine: { value: [new Vector4(), new Vector4(), new Vector4()] },
    uDrawn: { value: 0 },
    uScan: { value: -1 },
  };
  private readonly glass = {
    ...this.pen,
    uPage: { value: null as Texture | null },
    uAt: { value: new Vector2(0.5, 0.5) },
    uShown: { value: 1 },
  };
  private readonly looks = {
    shell: new MeshPhysicalMaterial({
      color: this.isLight ? "#dcd6d4" : "#4b474a",
      metalness: this.isLight ? 0.05 : 0.6,
      roughness: 0.38,
      clearcoat: 0.5,
      clearcoatRoughness: 0.35,
    }),
    dark: new MeshStandardMaterial({ color: "#1b181a", metalness: 0.6, roughness: 0.5 }),
    steel: new MeshStandardMaterial({ color: "#cfcaca", metalness: 1, roughness: 0.2 }),
    brushed: new MeshStandardMaterial({ color: "#878182", metalness: 1, roughness: 0.36 }),
    rubber: new MeshStandardMaterial({ color: "#090708", roughness: 0.9 }),
    red: new MeshStandardMaterial({
      color: "#ff2436",
      roughness: 0.35,
      emissive: "#ff2436",
      emissiveIntensity: 0.6,
    }),
    light: new MeshBasicMaterial({ color: new Color("#ff4a57").multiplyScalar(2.2) }),
  };
  private readonly paper: Mesh<PlaneGeometry, MeshStandardMaterial>;
  private readonly display = document.createElement("canvas");
  private readonly displayPicture: CanvasTexture;
  private pages: { picture: CanvasTexture; boxes: Box[] }[] = [];
  /** Which page lies in the machine, and which one is on its way. */
  private shown = 0;
  private next = 0;
  private swap = 1;
  private displayed = "";
  private readonly at = new Vector2();

  constructor(...stage: ConstructorParameters<typeof Stage>) {
    super(...stage);
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = PCFShadowMap;
    this.scene.environment = studio(
      this.renderer,
      [
        ["#fff6f2", 7, 5, 1.4, -2, 5, 2],
        ["#ff2a3c", this.isLight ? 1.2 : 9, 2, 5, 5, 1.5, -3],
        ["#ff2a3c", this.isLight ? 0.8 : 5, 5, 2, -4, 1, -5],
        ["#ffffff", 5, 0.7, 4, -5, 2, 2],
      ],
      this.isLight ? "#cfc9c8" : undefined,
    );
    this.scene.environmentIntensity = 0.75;
    const lamp = new SpotLight("#fff6f1", this.isLight ? 45 : 60, 14, 0.5, 0.7, 2);
    lamp.position.set(-2.6, 5, 2.2);
    lamp.castShadow = true;
    lamp.shadow.mapSize.set(1024, 1024);
    lamp.shadow.radius = 4;
    lamp.shadow.bias = -0.0004;
    lamp.shadow.normalBias = 0.02;
    const back = new DirectionalLight("#ff3546", this.isLight ? 0.4 : 3);
    back.position.set(3, 1.6, -4);
    this.scene.add(lamp, lamp.target, back);

    this.buildFloor();
    this.buildBody();
    this.paper = this.buildPaper();
    this.buildBridge();
    this.buildLens();
    this.displayPicture = this.buildDisplay();
    this.note("right", (at) => {
      this.lens.localToWorld(at.set(0.2, 0.02, -0.2));
      const x = Math.round((this.at.x / WIDE + 0.5) * 210);
      const y = Math.round((this.at.y / TALL + 0.5) * 297);
      return `${x} × ${y} mm`;
    });
  }

  protected view(width: number): View {
    const place = { yaw: 0.52, pitch: 0.62, target: [0, 0, 0.1] as View["target"] };
    if (this.frame === "panel" || width < 820) {
      return { ...place, at: [0.5, 0.5], fit: [0.98, 0.96], size: [3.3, 3] };
    }
    return { ...place, at: [0.68, 0.5], fit: [0.6, 0.95], size: [3.4, 3.05] };
  }

  protected change(before: Story) {
    const { sheets, proof } = this.story;
    if (sheets === before.sheets && proof === before.proof) return;
    for (const { picture } of this.pages) picture.dispose();
    this.pages = sheets.map((sheet, index) => {
      const canvas = document.createElement("canvas");
      const boxes = drawSheet(canvas, sheet, proof?.sheet === index ? proof.quote : "");
      return { picture: pictureOf(canvas, this.renderer), boxes };
    });
    this.show(clamp(this.shown, 0, sheets.length - 1));
  }

  /** Puts a page under the lens. */
  private show(index: number) {
    this.shown = index;
    const page = this.pages[index];
    if (!page) return;
    this.paper.material.map = this.glass.uPage.value = page.picture;
    this.paper.material.needsUpdate = true;
    this.pen.uDrawn.value = 0;
    this.pen.uLine.value.forEach((line, i) => {
      const box = page.boxes[i];
      line.set(box?.x ?? 0, box?.y ?? 0, box?.width ?? 0, box?.height ?? 0);
    });
  }

  private add(parent: Object3D, shape: BufferGeometry, look: Material, [x, y, z]: Place) {
    const mesh = new Mesh(shape, look);
    mesh.position.set(x, y, z);
    mesh.castShadow = mesh.receiveShadow = look instanceof MeshStandardMaterial;
    parent.add(mesh);
    return mesh;
  }

  private box(
    parent: Group,
    [width, height, depth]: Place,
    radius: number,
    look: Material,
    at: Place,
  ) {
    return this.add(parent, new RoundedBoxGeometry(width, height, depth, 4, radius), look, at);
  }

  private rod(
    parent: Group,
    radius: number,
    length: number,
    look: Material,
    at: Place,
    along: "x" | "y" | "z" = "y",
    sides = 28,
  ) {
    const rod = this.add(parent, new CylinderGeometry(radius, radius, length, sides), look, at);
    if (along === "x") rod.rotation.z = Math.PI / 2;
    if (along === "z") rod.rotation.x = Math.PI / 2;
    return rod;
  }

  private buildFloor() {
    const look = new ShaderMaterial({
      transparent: true,
      depthWrite: false,
      uniforms: { uInk: { value: this.isLight ? 1 : 0 } },
      vertexShader: `
        varying vec2 vAt;
        void main() {
          vAt = (modelMatrix * vec4(position, 1.0)).xz;
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }`,
      fragmentShader: `
        varying vec2 vAt;
        uniform float uInk;
        void main() {
          vec2 cell = abs(fract(vAt * 1.6) - 0.5);
          vec2 pixel = fwidth(vAt * 1.6) * 1.3;
          vec2 near = smoothstep(0.5 - pixel, vec2(0.5), cell);
          float line = max(near.x, near.y);
          float glow = exp(-length(vAt - vec2(1.6, -1.5)) * 0.5);
          vec3 color = mix(vec3(0.004, 0.003, 0.003), vec3(0.2, 0.012, 0.022), glow);
          color += vec3(0.5, 0.1, 0.12) * line * (0.06 + 0.3 * glow);
          vec2 outside = max(abs(vAt) - vec2(1.15, 1.25), 0.0); // the shadow under the machine
          color *= 1.0 - 0.92 * exp(-length(outside) * 3.4);
          gl_FragColor = vec4(color, 1.0 - smoothstep(1.4, 5.0, length(vAt * vec2(0.8, 1.0))));
          if (uInk > 0.5) { // only the lines and the shadow, so that the page is the floor
            float shadow = 0.5 * exp(-length(outside) * 5.5);
            float grid = line * (0.12 + 0.3 * glow);
            gl_FragColor = vec4(mix(vec3(0.5, 0.05, 0.08), vec3(0.05, 0.02, 0.025), shadow / (shadow + grid + 0.001)), max(shadow, grid) * gl_FragColor.a);
          }
          #include <colorspace_fragment>
        }`,
    });
    const floor = this.add(this.scene, new CircleGeometry(9, 64), look, [0, -0.46, 0]);
    floor.rotation.x = -Math.PI / 2;
  }

  private buildBody() {
    const { shell, dark, steel, brushed, rubber, red } = this.looks;
    const body = new Group();
    this.scene.add(body);
    this.box(body, [2.34, 0.34, 2.62], 0.07, shell, [0, -0.05, 0]);
    this.box(body, [2.2, 0.12, 2.48], 0.04, dark, [0, -0.27, 0]);
    this.box(body, [2.36, 0.018, 2.64], 0.009, brushed, [0, -0.1, 0]);
    this.box(body, [1.74, 0.03, 2.32], 0.012, dark, [0, 0.13, 0]);
    for (const x of [-1, 1]) {
      for (const z of [-1.1, 1.1]) {
        this.rod(body, 0.1, 0.12, rubber, [x * 0.95, -0.39, z]);
        this.rod(body, 0.115, 0.03, brushed, [x * 0.95, -0.33, z]);
      }
      // The rails that the bridge runs on
      this.box(body, [0.16, 0.05, 2.46], 0.015, dark, [x * 1.02, 0.14, 0]);
      this.rod(body, 0.026, 2.4, steel, [x * 1.02, 0.205, 0], "z");
      for (const z of [-1.18, -0.4, 0.4, 1.18]) {
        this.box(body, [0.1, 0.075, 0.07], 0.012, brushed, [x * 1.02, 0.18, z]);
      }
      for (const z of [-1.24, 1.24]) {
        this.rod(body, 0.018, 0.012, steel, [x * 1.12, 0.124, z], "y", 6);
      }
    }
    const scale = new MeshStandardMaterial({
      map: pictureOf(ruler(), this.renderer),
      roughness: 0.5,
    });
    const strip = this.add(body, new PlaneGeometry(0.085, TALL * 1.024), scale, [
      -WIDE / 2 - 0.055,
      0.147,
      0,
    ]);
    strip.rotation.x = -Math.PI / 2;
    strip.castShadow = false;
    for (let i = 0; i < 9; i++) {
      this.box(body, [0.012, 0.13, 0.03], 0.005, rubber, [1.17, -0.02, -0.85 + i * 0.065]);
    }
    this.rod(body, 0.085, 0.07, brushed, [1.19, -0.01, 0.62], "x", 40);
    this.rod(body, 0.06, 0.02, red, [1.23, -0.01, 0.62], "x");
    this.rod(body, 0.03, 0.03, steel, [1.175, -0.01, 0.9], "x");
  }

  private buildPaper() {
    const flat = -Math.PI / 2;
    const body = new Group();
    this.scene.add(body);
    const blank = new MeshStandardMaterial({ color: "#e6dfdc", roughness: 0.9 });
    for (let i = 0; i < 4; i++) {
      const lean = i % 2 ? 1 : -1;
      const place: Place = [lean * 0.006, 0.1465 + i * 0.0011, i * 0.004];
      const page = this.add(body, new PlaneGeometry(WIDE, TALL), blank, place);
      page.rotation.set(flat, 0, lean * 0.004);
      page.castShadow = false;
    }
    const look = new MeshStandardMaterial({ roughness: 0.82, side: DoubleSide });
    look.onBeforeCompile = (shader) => {
      Object.assign(shader.uniforms, this.pen);
      shader.fragmentShader = shader.fragmentShader
        .replace("#include <common>", `#include <common>\n${PEN}\nuniform float uScan;`)
        .replace(
          "#include <map_fragment>",
          `#include <map_fragment>
          #ifdef USE_MAP
            diffuseColor.rgb = marked(vMapUv, diffuseColor.rgb);
          #endif`,
        )
        .replace(
          "#include <emissivemap_fragment>",
          `#include <emissivemap_fragment>
          #ifdef USE_MAP
            totalEmissiveRadiance += vec3(1.0, 0.1, 0.14) * exp(-abs(1.0 - vMapUv.y - uScan) * 60.0) * 0.8;
          #endif`,
        );
    };
    const paper = new Mesh(new PlaneGeometry(WIDE, TALL, 1, 40), look);
    paper.rotation.x = flat;
    paper.castShadow = paper.receiveShadow = true;
    body.add(paper);
    return paper;
  }

  /** The bridge moves along the page, and the carriage on it moves across. */
  private buildBridge() {
    const { shell, steel, brushed, rubber, red, light } = this.looks;
    const { bridge, carriage } = this;
    this.scene.add(bridge);
    bridge.add(carriage);
    for (const x of [-1.02, 1.02]) {
      this.box(bridge, [0.17, 0.1, 0.34], 0.03, shell, [x, 0.225, 0]);
      this.box(bridge, [0.11, 0.42, 0.2], 0.03, shell, [x, 0.42, 0]);
      this.rod(bridge, 0.03, 0.18, brushed, [x, 0.5, 0], "x");
      for (const z of [-0.12, 0.12]) this.rod(bridge, 0.014, 0.012, steel, [x, 0.28, z]);
    }
    this.box(bridge, [2.26, 0.13, 0.13], 0.03, shell, [0, 0.62, -0.03]);
    this.box(bridge, [2, 0.012, 0.02], 0.004, light, [0, 0.6, 0.037]);
    for (const y of [0.66, 0.575]) this.rod(bridge, 0.014, 2, steel, [0, y, 0.062], "x");
    for (let i = 0; i < 26; i++) {
      this.box(bridge, [0.05, 0.05, 0.075], 0.012, rubber, [-0.98 + i * 0.062, 0.715, -0.05]);
    }
    this.box(carriage, [0.26, 0.26, 0.13], 0.035, shell, [0, 0.62, 0.11]);
    this.box(carriage, [0.17, 0.03, 0.02], 0.008, red, [0, 0.69, 0.18]);
    for (const x of [-0.095, 0.095]) {
      for (const y of [0.53, 0.71]) this.rod(carriage, 0.011, 0.012, steel, [x, y, 0.177], "z");
    }
    this.box(carriage, [0.08, 0.2, 0.07], 0.02, brushed, [0, 0.45, 0.13]);
  }

  private buildLens() {
    const { steel, dark, brushed } = this.looks;
    const { lens } = this;
    lens.position.set(0, 0.36, LENS_REACH);
    this.carriage.add(lens);
    this.box(lens, [0.09, 0.05, 0.12], 0.015, brushed, [0, 0, 0.01 - LENS]);
    const flat = Math.PI / 2;
    this.add(lens, new TorusGeometry(LENS, 0.03, 20, 90), steel, [0, 0, 0]).rotation.x = flat;
    const side = new CylinderGeometry(LENS + 0.036, LENS + 0.036, 0.034, 90, 1, true);
    this.add(lens, side, dark, [0, -0.02, 0]);
    const white = new MeshBasicMaterial({ color: new Color(2, 1.7, 1.65) });
    const ring = new TorusGeometry(LENS - 0.026, 0.006, 10, 90);
    this.add(lens, ring, white, [0, -0.022, 0]).rotation.x = flat;

    const look = new ShaderMaterial({
      uniforms: this.glass,
      vertexShader: `
        varying vec2 vAt;
        void main() {
          vAt = position.xy;
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }`,
      fragmentShader: `${PEN}
        uniform sampler2D uPage;
        uniform vec2 uAt;
        uniform float uShown;
        varying vec2 vAt;
        vec3 page(vec2 offset) {
          vec2 uv = uAt + offset / vec2(${WIDE.toFixed(4)}, ${TALL.toFixed(4)});
          bool isOff = uv.x < 0.0 || uv.x > 1.0 || uv.y < 0.0 || uv.y > 1.0;
          return isOff ? vec3(0.03, 0.025, 0.027) : marked(uv, texture2D(uPage, uv).rgb);
        }
        void main() {
          float r = length(vAt) / ${LENS.toFixed(4)};
          // 2.5 times larger, and bent near the edge like thick glass
          vec2 offset = vAt * (1.0 - 0.16 * pow(r, 4.0)) / 2.5 * (1.0 + 0.55 * pow(r, 8.0));
          vec2 split = normalize(vAt + 1e-5) * 0.0011 * r * r;
          vec3 color = vec3(page(offset - split).r, page(offset).g, page(offset + split).b);
          color = mix(vec3(0.95, 0.92, 0.9), color, uShown);
          color *= 1.0 - 0.45 * smoothstep(0.72, 1.0, r);
          float shine = smoothstep(0.05, 0.0, abs(length(vAt / ${LENS.toFixed(4)} - vec2(0.25, -0.3)) - 1.02));
          color += vec3(1.0, 0.86, 0.84) * shine * smoothstep(-0.1, 0.8, vAt.y / ${LENS.toFixed(4)}) * 0.45;
          color += vec3(0.6, 0.06, 0.09) * pow(r, 6.0) * 0.6;
          gl_FragColor = vec4(color * 0.96, 1.0);
          #include <colorspace_fragment>
        }`,
    });
    this.add(lens, new CircleGeometry(LENS, 90), look, [0, 0.004, 0]).rotation.x = -flat;

    const beam = new ShaderMaterial({
      transparent: true,
      depthWrite: false,
      side: DoubleSide,
      blending: this.glowing,
      vertexShader: `
        varying float vUp;
        void main() {
          vUp = uv.y;
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }`,
      fragmentShader: `
        varying float vUp;
        void main() { gl_FragColor = vec4(1.0, 0.3, 0.33, 0.08 + 0.18 * (1.0 - vUp)); }`,
    });
    const cone = new CylinderGeometry(LENS * 0.95, LENS * 0.5, 0.19, 60, 1, true);
    this.add(lens, cone, beam, [0, -0.115, 0]);
    const lamp = new PointLight("#ffb0a8", 0.7, 1.6, 1.8);
    lamp.position.set(0, -0.06, 0);
    lens.add(lamp);
  }

  /** The front of the machine says what it is doing, in 0s and 1s. */
  private buildDisplay() {
    const front = new Group();
    this.scene.add(front);
    this.display.width = 2048;
    this.display.height = 200;
    const picture = pictureOf(this.display, this.renderer);
    this.box(front, [1.72, 0.2, 0.03], 0.02, this.looks.rubber, [0, -0.03, 1.305]);
    const look = new MeshBasicMaterial({ map: picture, toneMapped: false });
    this.add(front, new PlaneGeometry(1.66, 0.162), look, [0, -0.03, 1.3225]);
    return picture;
  }

  private writeState() {
    const lines = this.pages[this.shown]?.boxes.length ?? 0;
    const isFound = this.phase === "open" && lines > 0 && this.pen.uDrawn.value >= lines;
    // "Page 46, Article 22"
    const [page = ""] = this.story.sheets[this.shown]?.place.split(",") ?? [];
    const text = isFound ? "QUOTE FOUND" : `READING ${page.toUpperCase()}`;
    const pen = this.display.getContext("2d");
    if (!pen || text === this.displayed) return;
    this.displayed = text;
    const { bits, columns } = drawWithBits([text]);
    pen.fillStyle = "#080304";
    pen.fillRect(0, 0, 2048, 200);
    pen.fillStyle = "#ff5560";
    pen.font = `700 25px ${MONO}`;
    pen.textAlign = "center";
    pen.textBaseline = "middle";
    for (const { column, row, value } of bits) {
      pen.fillText(value, 1024 + (column - columns / 2) * 18, 28 + row * 24);
    }
    this.displayPicture.needsUpdate = true;
  }

  protected update(seconds: number) {
    this.writeState();
    this.changePage(seconds);
    const lines = this.pages[this.shown]?.boxes.length ?? 0;
    if (this.phase === "open" && this.swap === 1) {
      this.pen.uDrawn.value = clamp(this.pen.uDrawn.value + seconds * 1.3, 0, lines);
    }

    const goal = this.lensGoal();
    this.at.x = ease(this.at.x, (goal.x - 0.5) * WIDE, 5.5, seconds);
    this.at.y = ease(this.at.y, (goal.y - 0.5) * TALL, 5.5, seconds);
    this.bridge.position.z = this.at.y - LENS_REACH;
    this.carriage.position.x = this.at.x;
    this.glass.uAt.value.set(this.at.x / WIDE + 0.5, 0.5 - this.at.y / TALL);
    this.pen.uScan.value = this.at.y / TALL + 0.5;
  }

  /** During the scan every page passes under the lens, and the one with the proof stays. */
  private changePage(seconds: number) {
    const { sheets, proof } = this.story;
    const isScan = this.phase === "scan";
    const wanted = isScan
      ? Math.min(sheets.length - 1, Math.floor((this.age / SCAN_SECONDS) * sheets.length))
      : (proof?.sheet ?? this.shown);
    if (wanted !== this.shown && this.swap === 1) {
      this.next = wanted;
      this.swap = 0;
    }
    const before = this.swap;
    if (before < 1) this.swap = Math.min(1, before + seconds * (isScan ? 6 : 2.6));
    if (before < 0.5 && this.swap >= 0.5) this.show(this.next);
    const away = this.swap < 0.5 ? smooth(0, 0.5, this.swap) : 1 - smooth(0.5, 1, this.swap);
    this.paper.position.set(0, PAPER + away * 0.03, away * -1.2);
    this.paper.visible = away < 0.985;
    this.glass.uShown.value = 1 - away;
    if (before === 1) return;
    const shape = this.paper.geometry.getAttribute("position");
    for (let i = 0; i < shape.count; i++) {
      shape.setZ(i, away * 0.16 * Math.max(0, shape.getY(i) / TALL + 0.5) ** 2);
    }
    shape.needsUpdate = true;
    this.paper.geometry.computeVertexNormals();
  }

  /** Where the lens should be: under the pointer, or along the quote. From 0 to 1. */
  private lensGoal(): { x: number; y: number } {
    const { time } = this;
    if (this.phase === "scan") {
      const part = this.age / SCAN_SECONDS;
      return {
        x: 0.5 + 0.3 * Math.sin(part * 22),
        y: 0.12 + 0.76 * ((part * this.pages.length) % 1),
      };
    }
    if (this.isSteered) {
      this.ray.setFromCamera(this.pointer, this.camera);
      const { origin, direction } = this.ray.ray;
      const far = (0.3 - origin.y) / direction.y;
      return {
        x: clamp((origin.x + direction.x * far) / WIDE + 0.5, 0.06, 0.94),
        y: clamp((origin.z + direction.z * far) / TALL + 0.5, 0.05, 0.95),
      };
    }
    const boxes = this.pages[this.shown]?.boxes ?? [];
    const drawn = this.pen.uDrawn.value;
    const place = drawn < boxes.length ? drawn : boxes.length * (0.5 + 0.5 * Math.sin(time * 0.55));
    const index = Math.min(boxes.length - 1, Math.floor(place));
    const box = boxes[index];
    if (!box)
      return { x: 0.5 + 0.34 * Math.sin(time * 0.7), y: 0.5 + 0.38 * Math.sin(time * 0.43) };
    return {
      x: box.x + box.width * mix(0.12, 0.88, clamp(place - index)),
      y: box.y + box.height / 2,
    };
  }
}
